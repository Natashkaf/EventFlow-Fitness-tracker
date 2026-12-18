from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("SUPERSET_BASE", "http://localhost:8088/api/v1")
ADMIN_USER = os.environ.get("SUPERSET_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin")
CH_DB_NAME = os.environ.get("SUPERSET_CLICKHOUSE_DB_NAME", "EventFlow ClickHouse")
SCHEMA = os.environ.get("SUPERSET_CLICKHOUSE_SCHEMA", "fitness")

TOKEN = None
CSRF = None
_OPENER = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def _headers():
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    if CSRF:
        h["X-CSRFToken"] = CSRF
        h["Referer"] = BASE.rsplit("/api/v1", 1)[0] or "http://localhost:8088"
    return h


def _req(method, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + path, data=body, headers=_headers(), method=method)
    try:
        with _OPENER.open(req, timeout=40) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode() or "{}")
        except Exception:
            err = {"raw": str(exc)}
        return exc.code, err


def login():
    global TOKEN, CSRF
    code, data = _req(
        "POST",
        "/security/login",
        {
            "username": ADMIN_USER,
            "password": ADMIN_PASSWORD,
            "provider": "db",
            "refresh": True,
        },
    )
    if code != 200:
        sys.exit(f"login failed: {code} {data}")
    TOKEN = data["access_token"]
    code, data = _req("GET", "/security/csrf_token/")
    if code == 200 and isinstance(data, dict):
        CSRF = data.get("result")
    print(f"[auth] token={len(TOKEN)}, csrf={bool(CSRF)}")


def db_id():
    code, data = _req("GET", "/database/?q=(page_size:100)")
    for d in data.get("result", []):
        if d["database_name"] == CH_DB_NAME:
            return d["id"]
    names = [d.get("database_name") for d in data.get("result", [])]
    sys.exit(f"database {CH_DB_NAME!r} not found; available={names}")


def get_dataset_id(table_name):
    code, data = _req("GET", "/dataset/?q=(page_size:200)")
    for d in data.get("result", []):
        if d["table_name"] == table_name:
            return d["id"]
    return None


def refresh_dataset(ds_id: int) -> None:
    """Подтянуть колонки/типы из ClickHouse (иначе KPI часто дают Empty query)."""
    code, data = _req("PUT", f"/dataset/{ds_id}/refresh")
    if code not in (200, 201):
        # fallback для разных версий API
        code2, data2 = _req("PUT", f"/dataset/refresh", {"datasource_ids": [ds_id]})
        if code2 not in (200, 201):
            print(f"[dataset] refresh id={ds_id} warn: {code} {data} / {code2} {data2}")
            return
    print(f"[dataset] refresh id={ds_id} ok")


def upsert_dataset(db, table_name, schema=None, sql=None, is_physical=True):
    existing = get_dataset_id(table_name)
    if existing is not None:
        print(f"[dataset] '{table_name}' уже есть (id={existing})")
        # Virtual SQL мог устареть (например device_id AS device_id) — обновим.
        if sql and not is_physical:
            code, data = _req(
                "PUT",
                f"/dataset/{existing}",
                {"table_name": table_name, "sql": sql, "schema": schema},
            )
            if code not in (200, 201):
                print(f"[dataset] sql update warn id={existing}: {code} {data}")
            else:
                print(f"[dataset] sql обновлён id={existing}")
        refresh_dataset(existing)
        return existing
    payload = {"database": db, "table_name": table_name, "is_managed_externally": False}
    if is_physical:
        payload["schema"] = schema
    else:
        payload["sql"] = sql
        payload["schema"] = schema
    code, data = _req("POST", "/dataset/", payload)
    if code in (200, 201):
        new_id = data.get("id")
        print(f"[dataset] создан '{table_name}' id={new_id}")
        if new_id is not None:
            refresh_dataset(int(new_id))
        return new_id
    print(f"[dataset] ОШИБКА '{table_name}': {code} {data}")
    return None


# Calculated columns на MV read-модели (чеклист: производные метрики в Superset).
_MV_CALCULATED_COLUMNS = (
    {
        "column_name": "avg_calories",
        "expression": "sum_calories / nullif(n, 0)",
        "type": "FLOAT",
        "verbose_name": "Средние калории на тренировку (час)",
    },
    {
        "column_name": "anomaly_rate",
        "expression": "anomalies / nullif(n, 0)",
        "type": "FLOAT",
        "verbose_name": "Доля аномалий",
    },
    {
        "column_name": "calories_per_anomaly",
        "expression": "sum_calories / nullif(anomalies, 0)",
        "type": "FLOAT",
        "verbose_name": "Калории на аномалию",
    },
)


def ensure_calculated_columns(ds_id: int, calculated: tuple[dict, ...]) -> None:
    """Добавляет SQL calculated columns к датасету (идемпотентно)."""
    if ds_id is None:
        return
    code, data = _req("GET", f"/dataset/{ds_id}")
    if code != 200:
        print(f"[dataset] get id={ds_id} for calc columns fail: {code} {data}")
        return
    result = data.get("result") or {}
    existing = list(result.get("columns") or [])
    by_name = {c.get("column_name"): c for c in existing if c.get("column_name")}

    changed = False
    for calc in calculated:
        name = calc["column_name"]
        cur = by_name.get(name)
        if cur and (cur.get("expression") or "").strip():
            continue
        payload_col = {
            "column_name": name,
            "expression": calc["expression"],
            "type": calc.get("type") or "FLOAT",
            "verbose_name": calc.get("verbose_name") or name,
            "filterable": True,
            "groupby": True,
            "is_dttm": False,
        }
        if cur and cur.get("id") is not None:
            payload_col["id"] = cur["id"]
        by_name[name] = payload_col
        changed = True

    if not changed:
        print(f"[dataset] calculated columns уже есть id={ds_id}")
        return

    columns_out = []
    for col in by_name.values():
        item = {
            "column_name": col.get("column_name"),
            "type": col.get("type"),
            "expression": col.get("expression") or "",
            "verbose_name": col.get("verbose_name") or col.get("column_name"),
            "filterable": bool(col.get("filterable", True)),
            "groupby": bool(col.get("groupby", True)),
            "is_dttm": bool(col.get("is_dttm", False)),
        }
        if col.get("id") is not None:
            item["id"] = col["id"]
        columns_out.append(item)

    code, data = _req("PUT", f"/dataset/{ds_id}", {"columns": columns_out})
    if code not in (200, 201):
        print(f"[dataset] calculated columns PUT fail id={ds_id}: {code} {data}")
        return
    print(
        f"[dataset] calculated columns ok id={ds_id}: "
        + ", ".join(c["column_name"] for c in calculated)
    )


def get_chart_id(slice_name):
    code, data = _req("GET", "/chart/?q=(page_size:500)")
    by_name = {c["slice_name"]: c["id"] for c in data.get("result", [])}
    if slice_name in by_name:
        return by_name[slice_name]
    for alias in CHART_NAME_ALIASES.get(slice_name, []):
        if alias in by_name:
            return by_name[alias]
    return None


def _build_query_context(viz_type, ds_id, params):
    """query_context обязателен в свежем Superset — без него дашборд часто пустой."""
    form = dict(params)
    form["datasource"] = f"{ds_id}__table"
    form["viz_type"] = viz_type
    time_range = params.get("time_range") or "No filter"
    grain = params.get("time_grain_sqla")
    metrics = params.get("metrics") or []
    if params.get("metric") and not metrics:
        metrics = [params["metric"]]
    groupby = params.get("groupby") or []
    if isinstance(groupby, str):
        groupby = [groupby]

    if viz_type in (
        "echarts_timeseries_line",
        "echarts_timeseries_bar",
        "echarts_timeseries_scatter",
        "echarts_area",
    ):
        temporal_col = params.get("granularity_sqla") or "ts"
        x_raw = params.get("x_axis") or temporal_col
        # adhoc-ось: {"sqlExpression": "hour", "label": "час"} — label ≠ groupby, чтобы столбцы были разноцветными.
        if isinstance(x_raw, dict):
            x_expr = x_raw.get("sqlExpression") or x_raw.get("label") or temporal_col
            x_label = x_raw.get("label") or x_expr
            x_is_ref = bool(x_raw.get("isColumnReference", str(x_expr).isidentifier()))
        else:
            x_expr = x_raw
            x_label = x_raw
            x_is_ref = str(x_expr).isidentifier()
        # Категориальная ось (hour/city/type) — не timestamp; grain и TEMPORAL_RANGE только на ts.
        is_temporal_x = x_expr in (temporal_col, "ts", "timestamp")
        x_col = {
            "timeGrain": grain if is_temporal_x else None,
            "columnType": "BASE_AXIS",
            "sqlExpression": x_expr,
            "label": x_label,
            "expressionType": "SQL",
            "isColumnReference": x_is_ref if not is_temporal_x else True,
        }
        # series_columns: только groupby; если колонка совпадает с x_expr — оставляем, labels уже разные.
        series_cols = list(groupby)
        query = {
            "time_range": time_range,
            "filters": [
                {
                    "col": temporal_col,
                    "op": "TEMPORAL_RANGE",
                    "val": "No filter",
                }
            ],
            "extras": {
                "time_grain_sqla": grain if is_temporal_x else None,
                "having": "",
                "where": "",
            },
            "applied_time_extras": {},
            "columns": [x_col] + list(groupby),
            "metrics": metrics,
            "orderby": [[x_col, True]],
            "annotation_layers": [],
            "row_limit": params.get("row_limit") or 10000,
            "series_columns": series_cols,
            "series_limit": 0,
            "group_others_when_limit_reached": False,
            "order_desc": False,
            "url_params": {},
            "custom_params": {},
            "custom_form_data": {},
            "time_offsets": [],
        }
    elif viz_type == "table" and params.get("query_mode") == "raw":
        query = {
            "time_range": time_range,
            "filters": [],
            "extras": {"having": "", "where": ""},
            "columns": list(params.get("all_columns") or params.get("columns") or []),
            "metrics": [],
            "orderby": [],
            "row_limit": params.get("row_limit") or 10000,
            "series_columns": [],
            "url_params": {},
            "custom_params": {},
            "custom_form_data": {},
        }
    elif viz_type == "heatmap_v2":
        query = {
            "time_range": time_range,
            "filters": [],
            "extras": {"having": "", "where": ""},
            "columns": [c for c in (params.get("x_axis"), params.get("groupby")) if c],
            "metrics": metrics,
            "orderby": [],
            "row_limit": params.get("row_limit") or 10000,
            "series_columns": [],
            "url_params": {},
            "custom_params": {},
            "custom_form_data": {},
        }
    else:
        query = {
            "time_range": time_range,
            "filters": [],
            "extras": {"having": "", "where": ""},
            "columns": list(groupby),
            "metrics": metrics,
            "orderby": [],
            "row_limit": params.get("row_limit") or 10000,
            "series_columns": [],
            "url_params": {},
            "custom_params": {},
            "custom_form_data": {},
        }

    sql_wheres: list[str] = []
    for f in params.get("adhoc_filters") or []:
        if f.get("operator") == "TEMPORAL_RANGE" and f.get("subject"):
            col = f["subject"]
            if not any(x.get("col") == col and x.get("op") == "TEMPORAL_RANGE" for x in query["filters"]):
                query["filters"].append(
                    {
                        "col": col,
                        "op": "TEMPORAL_RANGE",
                        "val": f.get("comparator") or "No filter",
                    }
                )
        elif f.get("expressionType") == "SQL" and f.get("sqlExpression"):
            sql_wheres.append(f"({f['sqlExpression']})")
    if sql_wheres:
        extras = query.setdefault("extras", {})
        prev = (extras.get("where") or "").strip()
        joined = " AND ".join(sql_wheres)
        extras["where"] = f"({prev}) AND {joined}" if prev else joined

    return {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [query],
        "form_data": form,
        "result_format": "json",
        "result_type": "full",
    }


def upsert_chart(slice_name, viz_type, ds_id, params):
    existing = get_chart_id(slice_name)
    payload = {
        "slice_name": slice_name,
        "viz_type": viz_type,
        "datasource_id": ds_id,
        "datasource_type": "table",
        "params": json.dumps(params),
        "query_context": json.dumps(_build_query_context(viz_type, ds_id, params)),
    }
    if existing is not None:
        code, data = _req("PUT", f"/chart/{existing}", payload)
        if code in (200, 201):
            print(f"[chart] обновлён '{slice_name}' id={existing}")
            return existing
        print(f"[chart] ОШИБКА обновления '{slice_name}': {code} {data}")
        return existing
    code, data = _req("POST", "/chart/", payload)
    if code in (200, 201):
        cid = data.get("id")
        print(f"[chart] создан '{slice_name}' id={cid}")
        return cid
    print(f"[chart] ОШИБКА '{slice_name}': {code} {data}")
    return None


def verify_chart(ds_id, viz_type, params):
    qc = _build_query_context(viz_type, ds_id, params)
    qc["force"] = True
    code, data = _req("POST", "/chart/data", qc)
    if code in (200, 201) and isinstance(data, dict) and data.get("result"):
        res = data["result"][0] if data["result"] else {}
        if res.get("error"):
            return False
        return True
    return False


def sql_metric(expr, label=None):
    m = {"expressionType": "SQL", "sqlExpression": expr, "label": label or expr}
    if label:
        m["hasCustomLabel"] = True
    return m


def simple_metric(col, agg, label=None):
    return {
        "expressionType": "SIMPLE",
        "column": {"column_name": col, "type": "FLOAT"},
        "aggregate": agg,
        "label": label or f"{agg}({col})",
        "hasCustomLabel": bool(label),
    }


# Контрастная палитра + фиксированные цвета (читаемо на тёмной теме).
COLOR_SCHEME = "d3Category20"
CITY_COLORS = {
    "Moscow": "#5B8FF9",
    "Kazan": "#F6BD16",
    "Vladivostok": "#5AD8A6",
    "Irkutsk": "#E8684A",
    "Sochi": "#6DC8EC",
}
WORKOUT_COLORS = {
    "running": "#5B8FF9",
    "cycling": "#5AD8A6",
    "swimming": "#6DC8EC",
    "strength": "#E8684A",
    "hiit": "#F6BD16",
    "yoga": "#9270CA",
}
PLATFORM_COLORS = {
    "ios": "#5B8FF9",
    "android": "#5AD8A6",
    "watch": "#F6BD16",
    "web": "#9270CA",
}
# Часы 0–23 — радуга, чтобы столбцы/серии не были одного цвета.
HOUR_COLORS = {
    str(h): c
    for h, c in enumerate(
        [
            "#5B8FF9", "#61DDAA", "#65789B", "#F6BD16", "#7262FD", "#78D3F8",
            "#9661BC", "#F6903D", "#008685", "#F08BB4", "#5B8FF9", "#61DDAA",
            "#65789B", "#F6BD16", "#7262FD", "#78D3F8", "#9661BC", "#F6903D",
            "#008685", "#F08BB4", "#5B8FF9", "#61DDAA", "#65789B", "#F6BD16",
        ]
    )
}
METRIC_COLORS = {
    "средний пульс, уд/мин": "#FF7A45",
    "средние калории за тренировку": "#5B8FF9",
    "тренировок, шт": "#5AD8A6",
    "аномалий пульса, шт": "#E8684A",
}
ALL_LABEL_COLORS = {
    **CITY_COLORS,
    **WORKOUT_COLORS,
    **PLATFORM_COLORS,
    **HOUR_COLORS,
    **METRIC_COLORS,
}


def axis_dim(col: str, label: str) -> dict:
    """Ось X с отдельным label — можно одновременно groupby=col для разноцветных столбцов."""
    return {
        "expressionType": "SQL",
        "sqlExpression": col,
        "label": label,
        "columnType": "BASE_AXIS",
        "isColumnReference": col.isidentifier(),
    }


def chart_style(*, legend=False, rotate=0, show_value=False, multi=False, area=False):
    """Общие настройки читаемости для echarts-чартов."""
    style = {
        "color_scheme": COLOR_SCHEME,
        "label_colors": dict(ALL_LABEL_COLORS),
        "rich_tooltip": True,
        "tooltipTimeFormat": "smart_date",
        "truncateXAxis": False,
        "xAxisLabelRotation": rotate,
        "x_axis_title_margin": 52 if rotate else 28,
        "y_axis_title_margin": 36,
        "y_axis_format": "SMART_NUMBER",
        "show_value": show_value,
        "zoomable": False,
    }
    if legend:
        style.update({
            "show_legend": True,
            "legendOrientation": "top",
            "legendType": "scroll",
            "legendMargin": 16,
        })
    else:
        style["show_legend"] = False
    if multi:
        style["marker"] = True
        style["markerSize"] = 5
        style["strokeWidth"] = 2.5
    if area:
        style["area"] = True
        style["opacity"] = 0.55
        style["strokeWidth"] = 2.5
    return style


# Старые имена → чтобы upsert не плодил дубликаты после переименования.
CHART_NAME_ALIASES = {
    "Средняя длительность тренировки, мин": [
        "Средний пульс, уд/мин",
        "Средний пульс",
    ],
    "Всего тренировок, шт": ["Всего тренировок"],
    "Активных устройств за 24ч, шт": [
        "Аномалий пульса всего, шт",
        "Аномалий всего",
    ],
    "Устройств в сети, шт": ["Устройств в сети"],
    "Тренировок по дням (14 дней), шт": [
        "Тренировок за 24ч по часам, шт",
        "Средний пульс за 24 часа, уд/мин",
        "Пульс за 24 часа",
    ],
    "Средние калории за тренировку по городам": ["Калории по городам (7 дней)"],
    "Тренировок по месяцам, шт": [
        "Средний пульс по месяцам, уд/мин",
        "Сезонный ход (месяц)",
    ],
    "Тренировок по часам суток, шт": [
        "Средний пульс по часам суток, уд/мин",
        "Суточная кривая (час)",
    ],
    "Тренировок по городам (7 дней), шт": [
        "Средний пульс по часам и городам, уд/мин",
        "Суточный ритм по городам",
    ],
    "Число тренировок по типам, шт": ["Типы тренировок"],
    "Средняя дистанция по городам, км": [
        "Аномалии пульса по городам, шт",
        "Аномалии по городам",
    ],
    "Тренировок по платформе, шт": [
        "Распределение пульса по городам, уд/мин",
        "Распределение пульса по городам",
    ],
}


def temporal_filter(subject):
    return {
        "clause": "WHERE",
        "comparator": "No filter",
        "expressionType": "SIMPLE",
        "operator": "TEMPORAL_RANGE",
        "subject": subject,
    }


def main():
    login()
    db = db_id()
    print(f"DB: {CH_DB_NAME} id={db}, schema={SCHEMA}")

    workouts = get_dataset_id("workouts") or upsert_dataset(db, "workouts", schema=SCHEMA)
    devices = upsert_dataset(db, "devices", schema=SCHEMA)
    cities = upsert_dataset(db, "cities", schema=SCHEMA)

    # Физический VIEW поверх AggregatingMergeTree + Materialized View.
    mv_read = upsert_dataset(db, "workouts_hourly_mv_read", schema=SCHEMA)
    if mv_read is not None:
        ensure_calculated_columns(int(mv_read), _MV_CALCULATED_COLUMNS)

    workouts_city = upsert_dataset(
        db,
        "workouts_city",
        schema=SCHEMA,
        is_physical=False,
        sql=(
            "SELECT w.device_id AS device_id, w.city_id, w.timestamp, w.duration_seconds, "
            "w.calories, w.heart_rate, w.steps, w.workout_type, w.is_anomaly, "
            "w.anomaly_kind, w.distance_m, c.name AS city, d.name AS device, "
            "d.platform AS platform "
            f"FROM {SCHEMA}.workouts w "
            f"LEFT JOIN {SCHEMA}.cities c ON w.city_id = c.city_id "
            f"LEFT JOIN {SCHEMA}.devices d ON w.device_id = d.device_id"
        ),
    )
    current_workout = upsert_dataset(
        db,
        "current_workout",
        schema=SCHEMA,
        is_physical=False,
        sql=(
            "SELECT argMax(heart_rate, timestamp) AS current_hr, "
            "argMax(calories, timestamp) AS current_calories, "
            "argMax(steps, timestamp) AS current_steps, "
            "max(timestamp) AS last_ts "
            f"FROM {SCHEMA}.workouts"
        ),
    )
    workouts_hourly = upsert_dataset(
        db,
        "workouts_hourly",
        schema=SCHEMA,
        is_physical=False,
        sql=(
            "SELECT w.device_id, c.name AS city, toStartOfHour(w.timestamp) AS ts, "
            "toHour(w.timestamp) AS hour, toMonth(w.timestamp) AS month, "
            "round(avg(w.heart_rate), 2) AS avg_hr, "
            "round(avg(w.calories), 2) AS avg_calories, "
            "sum(w.is_anomaly) AS anomalies, count() AS n "
            f"FROM {SCHEMA}.workouts w "
            f"LEFT JOIN {SCHEMA}.cities c ON w.city_id = c.city_id "
            "GROUP BY w.device_id, c.name, ts, hour, month"
        ),
    )
    # Top-N в SQL: иначе table с row_limit=10 при 1200 устройствах всегда
    # показывает жёлтый ⚠ «row limit reached».
    latest_workouts = upsert_dataset(
        db,
        "latest_workouts",
        schema=SCHEMA,
        is_physical=False,
        sql=(
            "SELECT city, device, device_id, heart_rate, calories, workout_type, ts "
            "FROM ("
            "SELECT c.name AS city, d.name AS device, w.device_id AS device_id, "
            "argMax(w.heart_rate, w.timestamp) AS heart_rate, "
            "argMax(w.calories, w.timestamp) AS calories, "
            "argMax(w.workout_type, w.timestamp) AS workout_type, "
            "max(w.timestamp) AS ts "
            f"FROM {SCHEMA}.workouts w "
            f"LEFT JOIN {SCHEMA}.cities c ON w.city_id = c.city_id "
            f"LEFT JOIN {SCHEMA}.devices d ON w.device_id = d.device_id "
            "GROUP BY c.name, d.name, w.device_id"
            ") "
            "ORDER BY ts DESC "
            "LIMIT 10"
        ),
    )
    print(
        f"datasets: workouts={workouts}, devices={devices}, cities={cities}, "
        f"mv_read={mv_read}, city={workouts_city}, current={current_workout}, "
        f"hourly={workouts_hourly}, latest={latest_workouts}"
    )

    required = (
        workouts,
        devices,
        cities,
        mv_read,
        workouts_city,
        current_workout,
        workouts_hourly,
        latest_workouts,
    )
    if None in required:
        sys.exit(
            "не все датасеты созданы — дождитесь схемы ClickHouse "
            "(generator.ensure_schema) и повторите bootstrap"
        )

    charts = []

    def add(name, viz, ds, params):
        cid = upsert_chart(name, viz, ds, params)
        ok = verify_chart(ds, viz, params) if cid else False
        print(f"   [verify] '{name}' -> {'OK' if ok else 'FAIL'}")
        charts.append((name, cid, ok))

    # workouts_city: city + workout_type + platform — native-фильтры дашборда.
    add("Средняя длительность тренировки, мин", "big_number_total", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "big_number_total",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "metric": sql_metric("avg(duration_seconds) / 60", "средняя длительность, мин"),
        "adhoc_filters": [temporal_filter("timestamp")],
        "subheader": "", "color_picker": {"r": 114, "g": 98, "b": 253, "a": 1},
        "y_axis_format": ",.1f", "time_format": "smart_date",
        "header_font_size": 0.4, "subheader_font_size": 0.15,
    })
    add("Всего тренировок, шт", "big_number_total", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "big_number_total",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "metric": sql_metric("COUNT(*)", "тренировок, шт"),
        "adhoc_filters": [temporal_filter("timestamp")],
        "subheader": "", "color_picker": {"r": 91, "g": 143, "b": 249, "a": 1},
        "y_axis_format": "SMART_NUMBER", "time_format": "smart_date",
        "header_font_size": 0.4, "subheader_font_size": 0.15,
    })
    add("Активных устройств за 24ч, шт", "big_number_total", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "big_number_total",
        "time_range": "now - 1 day : now", "granularity_sqla": "timestamp",
        "metric": sql_metric("uniqExact(device_id)", "активных устройств за 24ч"),
        "adhoc_filters": [temporal_filter("timestamp")],
        "subheader": "",
        "color_picker": {"r": 246, "g": 189, "b": 22, "a": 1},
        "y_axis_format": "SMART_NUMBER", "time_format": "smart_date",
        "header_font_size": 0.4, "subheader_font_size": 0.15,
    })
    # Уникальные device_id с активностью за 2 мин (= «в сети»), не типы ios/android/…
    add("Устройств в сети, шт", "big_number_total", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "big_number_total",
        "time_range": "now - 2 minutes : now", "granularity_sqla": "timestamp",
        "metric": sql_metric("uniqExact(device_id)", "устройств в сети, шт"),
        "adhoc_filters": [temporal_filter("timestamp")],
        "subheader": "", "color_picker": {"r": 90, "g": 216, "b": 166, "a": 1},
        "y_axis_format": "SMART_NUMBER", "time_format": "smart_date",
        "header_font_size": 0.4, "subheader_font_size": 0.15,
    })

    # Дата как YYYY-MM-DD — иначе '%d.%m' ставит 30.11 после 12.12.
    add("Тренировок по дням (14 дней), шт", "echarts_timeseries_line", mv_read, {
        "datasource": f"{mv_read}__table", "viz_type": "echarts_timeseries_line",
        "time_range": "No filter", "granularity_sqla": "ts",
        "x_axis": axis_dim(
            "formatDateTime(toStartOfDay(ts), '%Y-%m-%d')", "день"
        ),
        "metrics": [simple_metric("n", "SUM", "тренировок, шт")],
        "groupby": ["city"],
        "adhoc_filters": [
            temporal_filter("ts"),
            {
                "expressionType": "SQL",
                "clause": "WHERE",
                # 14 закрытых суток до вчера (без live/сегодня).
                "sqlExpression": (
                    "ts >= toStartOfDay(now('UTC')) - INTERVAL 15 DAY "
                    "AND ts < toStartOfDay(now('UTC')) - INTERVAL 1 DAY"
                ),
            },
        ],
        "series_type": "line", "smooth": True,
        "marker": True, "markerSize": 5,
        "row_limit": 10000,
        "x_axis_title": "день", "y_axis_title": "шт",
        **chart_style(legend=True, multi=True, rotate=30),
        "xAxisLabelInterval": 0,
        "x_axis_title_margin": 40,
    })
    # Не SUM калорий (миллиарды), а средний расход на тренировку.
    add("Средние калории за тренировку по городам", "echarts_timeseries_line", mv_read, {
        "datasource": f"{mv_read}__table", "viz_type": "echarts_timeseries_line",
        "time_range": "No filter", "granularity_sqla": "ts",
        "x_axis": axis_dim(
            "formatDateTime(toStartOfDay(ts), '%Y-%m-%d')", "день"
        ),
        "metrics": [sql_metric("SUM(sum_calories) / nullIf(SUM(n), 0)", "средние калории за тренировку")],
        "groupby": ["city"],
        "adhoc_filters": [
            temporal_filter("ts"),
            {
                "expressionType": "SQL",
                "clause": "WHERE",
                "sqlExpression": (
                    "ts >= toStartOfDay(now('UTC')) - INTERVAL 8 DAY "
                    "AND ts < toStartOfDay(now('UTC'))"
                ),
            },
        ],
        "series_type": "line", "smooth": True,
        "row_limit": 10000,
        "x_axis_title": "день", "y_axis_title": "ккал за тренировку",
        **chart_style(legend=True, multi=True, rotate=30),
        "y_axis_format": ",.0f",
        "xAxisLabelInterval": 0,
    })
    # Без текущего месяца: live заливает «сейчас» и схлопывает шкалу.
    add("Тренировок по месяцам, шт", "echarts_timeseries_line", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "echarts_timeseries_line",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "x_axis": axis_dim(
            "formatDateTime(toStartOfMonth(timestamp), '%Y-%m')", "месяц"
        ),
        "metrics": [sql_metric("COUNT(*)", "тренировок, шт")],
        "groupby": ["city"],
        "adhoc_filters": [
            temporal_filter("timestamp"),
            {
                "expressionType": "SQL",
                "clause": "WHERE",
                "sqlExpression": "timestamp < toStartOfMonth(now('UTC'))",
            },
        ],
        "series_type": "line", "smooth": True,
        "marker": True, "markerSize": 6, "show_value": False,
        "row_limit": 10000,
        "x_axis_title": "месяц", "y_axis_title": "шт",
        **chart_style(legend=True, multi=True, rotate=30),
        "zoomable": False,
        "truncateYAxis": False,
        "y_axis_bounds": [0, None],
        "xAxisLabelInterval": 0,
    })

    # Один цвет: час уже на оси X; groupby=hour давал «радугу» без понятной легенды.
    # Без сегодня: live пишет всё в текущий час → «игла» на одном столбце.
    add("Тренировок по часам суток, шт", "echarts_timeseries_bar", mv_read, {
        "datasource": f"{mv_read}__table", "viz_type": "echarts_timeseries_bar",
        "time_range": "No filter", "granularity_sqla": "ts",
        "x_axis": "hour",
        "metrics": [simple_metric("n", "SUM", "тренировок, шт")],
        "groupby": [],
        "adhoc_filters": [
            temporal_filter("ts"),
            {
                "expressionType": "SQL",
                "clause": "WHERE",
                "sqlExpression": "ts < toStartOfDay(now('UTC'))",
            },
        ],
        "row_limit": 10000,
        "x_axis_title": "час суток (0–23)", "y_axis_title": "шт",
        **chart_style(legend=False, show_value=True, rotate=0),
        "zoomable": False,
        "xAxisLabelInterval": 0,
    })
    add("Тренировок по городам (7 дней), шт", "echarts_timeseries_bar", mv_read, {
        "datasource": f"{mv_read}__table", "viz_type": "echarts_timeseries_bar",
        "time_range": "now - 7 days : now", "granularity_sqla": "ts",
        "x_axis": axis_dim("city", "город"),
        "metrics": [simple_metric("n", "SUM", "тренировок, шт")],
        "groupby": [],
        "adhoc_filters": [temporal_filter("ts")],
        "row_limit": 1000,
        "x_axis_title": "город", "y_axis_title": "шт",
        **chart_style(legend=False, show_value=True, rotate=0),
        "x_axis_title_margin": 28,
    })
    add("Число тренировок по типам, шт", "echarts_timeseries_bar", workouts, {
        "datasource": f"{workouts}__table", "viz_type": "echarts_timeseries_bar",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "x_axis": axis_dim("workout_type", "тип"),
        "metrics": [sql_metric("COUNT(*)", "тренировок, шт")],
        "groupby": [],
        "adhoc_filters": [temporal_filter("timestamp")],
        "row_limit": 1000,
        "x_axis_title": "тип тренировки", "y_axis_title": "шт",
        # Короткие категории — горизонтально; легенда не нужна
        **chart_style(legend=False, show_value=True, rotate=0),
        "x_axis_title_margin": 28,
    })
    add("Средняя дистанция по городам, км", "echarts_timeseries_bar", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "echarts_timeseries_bar",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "x_axis": axis_dim("city", "город"),
        "metrics": [sql_metric("avg(distance_m) / 1000", "средняя дистанция, км")],
        "groupby": [],
        "adhoc_filters": [temporal_filter("timestamp")],
        "row_limit": 1000,
        "x_axis_title": "город", "y_axis_title": "км",
        **chart_style(legend=False, show_value=True, rotate=0),
        "y_axis_format": ",.2f",
        "x_axis_title_margin": 28,
    })
    add("Тренировок по платформе, шт", "echarts_timeseries_bar", workouts_city, {
        "datasource": f"{workouts_city}__table", "viz_type": "echarts_timeseries_bar",
        "time_range": "No filter", "granularity_sqla": "timestamp",
        "x_axis": axis_dim("platform", "платформа"),
        "metrics": [sql_metric("COUNT(*)", "тренировок, шт")],
        "groupby": [],
        "adhoc_filters": [temporal_filter("timestamp")],
        "row_limit": 1000,
        "x_axis_title": "платформа", "y_axis_title": "шт",
        **chart_style(legend=False, show_value=True, rotate=0),
        "x_axis_title_margin": 28,
    })

    add("Последние тренировки по устройствам", "table", latest_workouts, {
        "datasource": f"{latest_workouts}__table", "viz_type": "table",
        "query_mode": "raw",
        "time_range": "No filter", "granularity_sqla": "ts",
        "columns": ["city", "device", "heart_rate", "calories", "workout_type", "ts"],
        "all_columns": ["city", "device", "heart_rate", "calories", "workout_type", "ts"],
        "metrics": [], "percent_metrics": [],
        "adhoc_filters": [temporal_filter("ts")],
        "row_limit": 100,
        "order_by_cols": [], "table_timestamp_format": "%Y-%m-%d %H:%M",
        "column_config": {
            "heart_rate": {"d3NumberFormat": ".0f", "horizontalAlign": "right"},
            "calories": {"d3NumberFormat": ".0f", "horizontalAlign": "right"},
        },
        "align_pn": False, "color_pn": False, "table_filter": False,
        "include_search": True, "allow_rearrange_columns": True,
        "server_pagination": False,
    })

    ok = [c for c in charts if c[2]]
    print(f"\n=== Итог: {len(ok)}/{len(charts)} чартов OK ===")
    for name, cid, good in charts:
        print(f"  {'OK ' if good else 'FAIL'} id={cid} {name}")


if __name__ == "__main__":
    main()
