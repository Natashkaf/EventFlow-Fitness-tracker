from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("SUPERSET_BASE", "http://localhost:8088/api/v1")
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
TITLE = "Фитнес — пайплайн данных"
SLUG = "fitness-dashboard"

CHARTS = {
    "Средняя длительность тренировки, мин": None,
    "Всего тренировок, шт": None,
    "Активных устройств за 24ч, шт": None,
    "Устройств в сети, шт": None,
    "Тренировок по дням (14 дней), шт": None,
    "Средние калории за тренировку по городам": None,
    "Тренировок по месяцам, шт": None,
    "Тренировок по часам суток, шт": None,
    "Тренировок по городам (7 дней), шт": None,
    "Число тренировок по типам, шт": None,
    "Средняя дистанция по городам, км": None,
    "Тренировок по платформе, шт": None,
    "Последние тренировки по устройствам": None,
}

TOK = None
CSRF = None


def req(m, p, d=None, auth=False):
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if auth:
        h["Authorization"] = "Bearer " + TOK
        if CSRF:
            h["X-CSRFToken"] = CSRF
            h["Referer"] = BASE.rsplit("/api/v1", 1)[0] or "http://localhost:8088"
    r = urllib.request.Request(
        BASE + p,
        data=json.dumps(d).encode() if d is not None else None,
        headers=h,
        method=m,
    )
    try:
        with OP.open(r, timeout=40) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def resolve_chart_ids():
    code, data = req("GET", "/chart/?q=(page_size:200)", auth=True)
    if code != 200:
        raise SystemExit(f"[charts] не удалось получить список чартов ({code}): {data}")

    by_name = {c["slice_name"]: c["id"] for c in data.get("result", [])}
    missing = []
    for name in list(CHARTS):
        if CHARTS[name] is not None:
            continue
        if name in by_name:
            CHARTS[name] = by_name[name]
        else:
            missing.append(name)

    if missing:
        print("[charts] не найдены чарты:")
        for name in missing:
            print(f"  - {name}")
        raise SystemExit(1)

    print("[charts] найдены:")
    for name, cid in CHARTS.items():
        print(f"  {cid:4} | {name}")


def dataset_id(table_name: str) -> int | None:
    code, data = req("GET", "/dataset/?q=(page_size:200)", auth=True)
    if code != 200:
        return None
    for row in data.get("result", []):
        if row.get("table_name") == table_name:
            return int(row["id"])
    return None


def chart_node(slice_id, width, height):
    return {
        "children": [],
        "id": f"CHART-{slice_id}",
        "type": "CHART",
        "meta": {
            "width": width,
            "height": height,
            "sliceId": slice_id,
            "sliceName": next((k for k, v in CHARTS.items() if v == slice_id), ""),
            "chartId": slice_id,
        },
    }


def column_node(cid, children, width):
    return {
        "children": children,
        "id": f"COLUMN-{cid}",
        "type": "COLUMN",
        "meta": {"width": width, "background": "BACKGROUND_TRANSPARENT"},
    }


def build_layout():
    def col(col_id, slice_id, col_width, chart_height):
        return column_node(col_id, [f"CHART-{slice_id}"], col_width), {
            f"CHART-{slice_id}": chart_node(slice_id, col_width, chart_height)
        }

    pos = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"children": ["GRID_ID"], "id": "ROOT_ID", "type": "ROOT"},
        "HEADER_ID": {
            "id": "HEADER_ID",
            "type": "HEADER",
            "meta": {"text": TITLE, "background": "BACKGROUND_TRANSPARENT"},
        },
    }

    rows = {}
    row_ids = []
    charts = {}

    # Высоты только для ПЕРВОГО создания / FORCE_DEFAULT_LAYOUT.
    # Дальше bootstrap не трогает position_json — размеры правятся в UI.
    r1 = "ROW-KPI"
    row_ids.append(r1)
    row_kids = []
    for cid, name, w, h in [
        ("C-KPI-1", "Средняя длительность тренировки, мин", 3, 28),
        ("C-KPI-2", "Всего тренировок, шт", 3, 28),
        ("C-KPI-3", "Активных устройств за 24ч, шт", 3, 28),
        ("C-KPI-4", "Устройств в сети, шт", 3, 28),
    ]:
        coln, cnodes = col(cid, CHARTS[name], w, h)
        rows[f"COLUMN-{cid}"] = coln
        charts.update(cnodes)
        row_kids.append(f"COLUMN-{cid}")
    rows[r1] = {
        "children": row_kids,
        "id": r1,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    r2 = "ROW-24H"
    row_ids.append(r2)
    c, cn = col("C-24H", CHARTS["Тренировок по дням (14 дней), шт"], 12, 48)
    rows["COLUMN-C-24H"] = c
    charts.update(cn)
    rows[r2] = {
        "children": ["COLUMN-C-24H"],
        "id": r2,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    r3 = "ROW-TREND"
    row_ids.append(r3)
    kids = []
    for cid, name, w, h in [
        ("C-CITY", "Средние калории за тренировку по городам", 6, 45),
        ("C-SEAS", "Тренировок по месяцам, шт", 6, 45),
    ]:
        coln, cnodes = col(cid, CHARTS[name], w, h)
        rows[f"COLUMN-{cid}"] = coln
        charts.update(cnodes)
        kids.append(f"COLUMN-{cid}")
    rows[r3] = {
        "children": kids,
        "id": r3,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    r4 = "ROW-DIURNAL"
    row_ids.append(r4)
    kids = []
    for cid, name, w, h in [
        ("C-HEAT", "Тренировок по городам (7 дней), шт", 6, 42),
        ("C-DIUR", "Тренировок по часам суток, шт", 6, 42),
    ]:
        coln, cnodes = col(cid, CHARTS[name], w, h)
        rows[f"COLUMN-{cid}"] = coln
        charts.update(cnodes)
        kids.append(f"COLUMN-{cid}")
    rows[r4] = {
        "children": kids,
        "id": r4,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    r5 = "ROW-DIST"
    row_ids.append(r5)
    kids = []
    for cid, name, w, h in [
        ("C-PIE", "Число тренировок по типам, шт", 4, 42),
        ("C-ANOM", "Средняя дистанция по городам, км", 4, 42),
        ("C-BOX", "Тренировок по платформе, шт", 4, 42),
    ]:
        coln, cnodes = col(cid, CHARTS[name], w, h)
        rows[f"COLUMN-{cid}"] = coln
        charts.update(cnodes)
        kids.append(f"COLUMN-{cid}")
    rows[r5] = {
        "children": kids,
        "id": r5,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    r6 = "ROW-TABLE"
    row_ids.append(r6)
    c, cn = col("C-TABLE", CHARTS["Последние тренировки по устройствам"], 12, 45)
    rows["COLUMN-C-TABLE"] = c
    charts.update(cn)
    rows[r6] = {
        "children": ["COLUMN-C-TABLE"],
        "id": r6,
        "type": "ROW",
        "meta": {"background": "BACKGROUND_TRANSPARENT"},
    }

    pos["GRID_ID"] = {
        "children": row_ids,
        "id": "GRID_ID",
        "type": "GRID",
        "meta": {"width": 12, "chartConfiguration": {}},
    }
    pos.update(rows)
    pos.update(charts)
    return pos


def _select_targets(datasets: list[int | None], column: str) -> list[dict]:
    # Несколько datasetId: иначе фильтр не доходит до чартов на другом датасете.
    seen: set[int] = set()
    out: list[dict] = []
    for ds in datasets:
        if ds is None or ds in seen:
            continue
        seen.add(ds)
        out.append({"datasetId": ds, "column": {"name": column}})
    return out


def native_filters(
    chart_ids: list[int],
    workouts_ds: int | None,
    workouts_city_ds: int | None,
    mv_ds: int | None,
    latest_ds: int | None = None,
    *,
    time_exclude_ids: list[int] | None = None,
    select_exclude_ids: list[int] | None = None,
) -> list[dict]:
    # Интерактивные фильтры: время + тип тренировки + город.
    filters: list[dict] = []
    time_excl = [cid for cid in (time_exclude_ids or []) if cid]
    select_excl = [cid for cid in (select_exclude_ids or []) if cid]
    time_scope = {"rootPath": ["ROOT_ID"], "excluded": list(time_excl)}
    select_scope = {"rootPath": ["ROOT_ID"], "excluded": list(select_excl)}
    time_chart_ids = [cid for cid in chart_ids if cid not in set(time_excl)]
    select_chart_ids = [cid for cid in chart_ids if cid not in set(select_excl)]

    time_target_ds = workouts_city_ds or workouts_ds
    time_id = f"NATIVE_FILTER-{uuid.uuid4().hex[:8]}"
    filters.append(
        {
            "id": time_id,
            "name": "Период",
            "filterType": "filter_time",
            "targets": [{"datasetId": time_target_ds}] if time_target_ds else [{}],
            # "Last 7 days" = календарные дни БЕЗ сегодня → на свежих данных 0.
            "defaultDataMask": {
                "extraFormData": {},
                "filterState": {"value": "now - 7 days : now"},
                "ownState": {},
            },
            # enableEmptyFilter=True в Superset = «значение обязательно»
            "controlValues": {"enableEmptyFilter": False},
            "cascadeParentIds": [],
            "scope": time_scope,
            "type": "NATIVE_FILTER",
            "description": "Глобальный временной фильтр дашборда",
            "chartsInScope": time_chart_ids,
            "tabsInScope": [],
        }
    )

    type_targets = _select_targets(
        [workouts_city_ds, workouts_ds, latest_ds], "workout_type"
    )
    if type_targets:
        type_id = f"NATIVE_FILTER-{uuid.uuid4().hex[:8]}"
        filters.append(
            {
                "id": type_id,
                "name": "Тип тренировки",
                "filterType": "filter_select",
                "targets": type_targets,
                "defaultDataMask": {
                    "extraFormData": {},
                    "filterState": {},
                    "ownState": {},
                },
                "controlValues": {
                    "enableEmptyFilter": False,
                    "multiSelect": True,
                    "searchAllOptions": True,
                    "inverseSelection": False,
                    "defaultToFirstItem": False,
                },
                "cascadeParentIds": [],
                "scope": select_scope,
                "type": "NATIVE_FILTER",
                "description": "Фильтр по категории workout_type",
                "chartsInScope": select_chart_ids,
                "tabsInScope": [],
            }
        )

    # У сырого workouts нет колонки city
    city_targets = _select_targets(
        [workouts_city_ds, mv_ds, latest_ds], "city"
    )
    if city_targets:
        city_id = f"NATIVE_FILTER-{uuid.uuid4().hex[:8]}"
        filters.append(
            {
                "id": city_id,
                "name": "Город",
                "filterType": "filter_select",
                "targets": city_targets,
                "defaultDataMask": {
                    "extraFormData": {},
                    "filterState": {},
                    "ownState": {},
                },
                "controlValues": {
                    "enableEmptyFilter": False,
                    "multiSelect": True,
                    "searchAllOptions": True,
                    "inverseSelection": False,
                    "defaultToFirstItem": False,
                },
                "cascadeParentIds": [],
                "scope": select_scope,
                "type": "NATIVE_FILTER",
                "description": "Фильтр по городу",
                "chartsInScope": select_chart_ids,
                "tabsInScope": [],
            }
        )

    return filters


def main():
    global TOK, CSRF
    code, data = req(
        "POST",
        "/security/login",
        {
            "username": os.environ.get("SUPERSET_ADMIN_USER", "admin"),
            "password": os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin"),
            "provider": "db",
            "refresh": True,
        },
    )
    if code != 200 or "access_token" not in data:
        print(f"[auth] ОШИБКА логина ({code}): {json.dumps(data, ensure_ascii=False)[:500]}")
        raise SystemExit(1)
    TOK = data["access_token"]
    _, c = req("GET", "/security/csrf_token/", auth=True)
    CSRF = c.get("result")
    print(f"[auth] token={len(TOK)}, csrf={bool(CSRF)}")

    resolve_chart_ids()
    chart_ids = list(CHARTS.values())
    workouts_ds = dataset_id("workouts")
    workouts_city_ds = dataset_id("workouts_city")
    mv_ds = dataset_id("workouts_hourly_mv_read")

    q = "(filters:!((col:slug,opr:eq,value:'fitness-dashboard')),page_size:10)"
    code, data = req("GET", f"/dashboard/?q={q}", auth=True)
    existing = None
    for d in data.get("result", []):
        existing = d["id"]

    # Размеры плиток живут в Superset UI. Код их не перезаписывает,
    # кроме первого создания или FORCE_DEFAULT_LAYOUT=1.
    force_default = os.environ.get("FORCE_DEFAULT_LAYOUT", "").strip() in {
        "1",
        "true",
        "yes",
    }
    position = None
    if existing and not force_default:
        _, dash = req("GET", f"/dashboard/{existing}", auth=True)
        result = dash.get("result") or {}
        raw = result.get("position_json") or "{}"
        try:
            saved = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except json.JSONDecodeError:
            saved = {}
        if not saved:
            meta_raw = result.get("json_metadata") or "{}"
            try:
                meta = json.loads(meta_raw) if isinstance(meta_raw, str) else (meta_raw or {})
            except json.JSONDecodeError:
                meta = {}
            saved = meta.get("positions") or {}
        chart_nodes = [
            n for n in saved.values()
            if isinstance(n, dict) and n.get("type") == "CHART"
        ]
        if chart_nodes:
            position = saved
            print(
                f"[dash] сохраняем раскладку из UI "
                f"({len(chart_nodes)} чартов, height не трогаем)"
            )
    if position is None:
        position = build_layout()
        print("[dash] первичная раскладка (только create/FORCE)")

    metadata = {
        "timed_refresh_immune_slices": [],
        "expanded_slices": {},
        # Авто-обновление дашборда секунды между refresh.
        "refresh_frequency": 30,
        "default_filters": "{}",
        "chart_configuration": {},
        "color_scheme": "supersetColors",
        "cross_filters_enabled": True,
        "shared_label_colors": {},
        "label_colors": {},
        "chart_customization_config": [],
        # Месячный чарт / online KPI: свои окна времени.
        # Таблица latest_workouts в scope города/типа
        "native_filter_configuration": native_filters(
            chart_ids,
            workouts_ds,
            workouts_city_ds,
            mv_ds,
            latest_ds=dataset_id("latest_workouts"),
            time_exclude_ids=[
                cid
                for cid in (
                    CHARTS.get("Тренировок по месяцам, шт"),
                    CHARTS.get("Тренировок по дням (14 дней), шт"),
                    CHARTS.get("Последние тренировки по устройствам"),
                    CHARTS.get("Устройств в сети, шт"),
                    CHARTS.get("Активных устройств за 24ч, шт"),
                )
                if cid
            ],
            select_exclude_ids=[],
        ),
        "filter_bar_orientation": "VERTICAL",
        "show_native_filters": True,
        "positions": position,
    }

    payload = {
        "dashboard_title": TITLE,
        "slug": SLUG,
        "published": True,
        "css": "",
        "json_metadata": json.dumps(metadata),
        "position_json": json.dumps(position),
    }

    if existing:
        code, data = req("PUT", f"/dashboard/{existing}", payload, auth=True)
        print(f"[dash] обновлён id={existing} ({code})")
        if code not in (200, 201):
            print(f"[dash] ОШИБКА: {json.dumps(data, ensure_ascii=False)[:1500]}")
            raise SystemExit(1)
    else:
        code, data = req("POST", "/dashboard/", payload, auth=True)
        if code not in (200, 201):
            print(f"[dash] ОШИБКА создания ({code}): {json.dumps(data, ensure_ascii=False)[:1500]}")
            raise SystemExit(1)
        existing = data.get("id") or data.get("result", {}).get("id")
        print(f"[dash] создан id={existing} ({code})")
        # Create не вызывает set_dash_metadata — повторный PUT связывает чарты.
        code, data = req("PUT", f"/dashboard/{existing}", payload, auth=True)
        print(f"[dash] привязка charts -> {code}")
        if code not in (200, 201):
            print(f"[dash] ОШИБКА привязки: {json.dumps(data, ensure_ascii=False)[:1500]}")
            raise SystemExit(1)

    # sanity: charts должны быть привязаны
    _, dash = req("GET", f"/dashboard/{existing}", auth=True)
    linked = dash.get("result", {}).get("charts") or []
    print(f"[dash] чартов в раскладке: {len(chart_ids)}, привязано: {len(linked)}")
    if len(linked) == 0:
        raise SystemExit("[dash] чарты не привязаны к дашборду (charts=[])")
    print(f"[dash] native filters: период + тип тренировки + город")
    print(f"[dash] URL: http://localhost:8088/superset/dashboard/{existing}/")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
