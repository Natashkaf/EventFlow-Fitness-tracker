from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("SUPERSET_BASE", "http://localhost:8088/api/v1")
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
TOK = CSRF = None

KPI_TOTAL = "Всего тренировок, шт"
KPI_ACTIVE_24H = "Активных устройств за 24ч, шт"
KPI_DEVICES = "Устройств в сети, шт"
KPI_DURATION = "Средняя длительность тренировки, мин"
CHART_24H = "Тренировок по дням (14 дней), шт"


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


def temporal_filter(subject):
    return {
        "clause": "WHERE",
        "comparator": "No filter",
        "expressionType": "SIMPLE",
        "operator": "TEMPORAL_RANGE",
        "subject": subject,
    }


def charts_by_name():
    code, data = req("GET", "/chart/?q=(page_size:200)", auth=True)
    if code != 200:
        raise SystemExit(f"[charts] ошибка ({code}): {data}")
    return {c["slice_name"]: c for c in data.get("result", [])}


def require_chart(by_name, title):
    ch = by_name.get(title)
    if not ch:
        raise SystemExit(f"[charts] не найден чарт «{title}»")
    return ch


def update_from_existing(ch, params_patch: dict):
    """Обновляет params, сохраняя datasource/viz_type чарта."""
    cid = ch["id"]
    code, full = req("GET", f"/chart/{cid}", auth=True)
    if code != 200:
        print(f"[update] не удалось прочитать id={cid}: {code}")
        return False
    result = full.get("result", {})
    params = json.loads(result.get("params") or "{}")
    params.update(params_patch)
    # убираем subheader у KPI, чтобы высота совпадала с соседями
    if result.get("viz_type") == "big_number_total":
        params["subheader"] = ""
    payload = {
        "slice_name": result.get("slice_name") or ch.get("slice_name"),
        "viz_type": result.get("viz_type"),
        "datasource_id": result.get("datasource_id"),
        "datasource_type": "table",
        "params": json.dumps(params),
    }
    code, data = req("PUT", f"/chart/{cid}", payload, auth=True)
    print(f"[update] id={cid} ({payload['slice_name']}) -> {code}")
    if code not in (200, 201):
        print("   ", json.dumps(data, ensure_ascii=False)[:300])
        return False
    return True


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
        print(f"[auth] ОШИБКА ({code}): {json.dumps(data, ensure_ascii=False)[:500]}")
        raise SystemExit(1)
    TOK = data["access_token"]
    _, c = req("GET", "/security/csrf_token/", auth=True)
    CSRF = c.get("result")
    print(f"[auth] ok, csrf={bool(CSRF)}")

    by_name = charts_by_name()

    kpi_common = {
        "subheader": "",
        "header_font_size": 0.4,
        "subheader_font_size": 0.15,
    }
    for title, subject in [
        (KPI_TOTAL, "timestamp"),
        (KPI_DURATION, "timestamp"),
    ]:
        ch = require_chart(by_name, title)
        update_from_existing(
            ch,
            {
                **kpi_common,
                "adhoc_filters": [temporal_filter(subject)],
                "time_range": "No filter",
                "granularity_sqla": subject,
            },
        )

    # «В сети» = uniqExact(device_id) за последние 2 минуты, не типы устройств.
    ch = require_chart(by_name, KPI_DEVICES)
    update_from_existing(
        ch,
        {
            **kpi_common,
            "adhoc_filters": [temporal_filter("timestamp")],
            "time_range": "now - 2 minutes : now",
            "granularity_sqla": "timestamp",
            "metric": {
                "expressionType": "SQL",
                "sqlExpression": "uniqExact(device_id)",
                "label": "устройств в сети, шт",
                "hasCustomLabel": True,
            },
        },
    )

    ch = require_chart(by_name, KPI_ACTIVE_24H)
    update_from_existing(
        ch,
        {
            **kpi_common,
            "adhoc_filters": [temporal_filter("timestamp")],
            "time_range": "now - 1 day : now",
            "granularity_sqla": "timestamp",
        },
    )

    ch = require_chart(by_name, CHART_24H)
    update_from_existing(
        ch,
        {
            "time_range": "No filter",
            "adhoc_filters": [
                temporal_filter("ts"),
                {
                    "expressionType": "SQL",
                    "clause": "WHERE",
                    # Согласовано с provision: 14 дней, без последних 3 суток (burst/live).
                    "sqlExpression": (
                        "ts >= toStartOfDay(now('UTC')) - INTERVAL 17 DAY "
                        "AND ts < toStartOfDay(now('UTC')) - INTERVAL 3 DAY"
                    ),
                },
            ],
            "granularity_sqla": "ts",
            "x_axis": {
                "expressionType": "SQL",
                "sqlExpression": "formatDateTime(toStartOfDay(ts), '%d.%m')",
                "label": "день",
                "columnType": "BASE_AXIS",
                "isColumnReference": False,
            },
            "xAxisLabelRotation": 30,
            "x_axis_title_margin": 40,
            "zoomable": False,
            "xAxisLabelInterval": 0,
        },
    )

    ch_hour = require_chart(by_name, "Тренировок по часам суток, шт")
    update_from_existing(
        ch_hour,
        {
            "time_range": "No filter",
            "adhoc_filters": [
                temporal_filter("ts"),
                {
                    "expressionType": "SQL",
                    "clause": "WHERE",
                    # Live пишет в текущий час — без сегодня профиль суток ровный.
                    "sqlExpression": "ts < toStartOfDay(now('UTC'))",
                },
            ],
            "zoomable": False,
            "xAxisLabelInterval": 0,
            "show_legend": False,
        },
    )

    for title, patch in [
        (
            "Число тренировок по типам, шт",
            {
                "groupby": [],
                "xAxisLabelRotation": 0,
                "x_axis_title_margin": 28,
                "zoomable": False,
                "show_legend": False,
                "row_limit": 1000,
            },
        ),
        (
            "Тренировок по городам (7 дней), шт",
            {
                "groupby": [],
                "xAxisLabelRotation": 0,
                "x_axis_title_margin": 28,
                "zoomable": False,
                "show_legend": False,
                "row_limit": 1000,
                # Без сегодняшнего live-часа (иначе один город/час доминирует).
                "time_range": "now - 8 days : now - 1 day",
            },
        ),
        (
            "Средняя дистанция по городам, км",
            {
                "groupby": [],
                "xAxisLabelRotation": 0,
                "x_axis_title_margin": 28,
                "zoomable": False,
                "show_legend": False,
                "row_limit": 1000,
            },
        ),
        (
            "Тренировок по платформе, шт",
            {
                "groupby": [],
                "xAxisLabelRotation": 0,
                "x_axis_title_margin": 28,
                "zoomable": False,
                "show_legend": False,
                "row_limit": 1000,
            },
        ),
        (
            "Тренировок по месяцам, шт",
            {"zoomable": False, "truncateYAxis": False, "y_axis_bounds": [0, None]},
        ),
        (
            "Последние тренировки по устройствам",
            {"row_limit": 100},
        ),
    ]:
        update_from_existing(require_chart(by_name, title), patch)

    print("[done] KPI + подписи осей обновлены")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
