import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("SUPERSET_BASE", "http://localhost:8088/api/v1")
ADMIN_USER = os.environ.get("SUPERSET_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin")

OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
TOK = None
CSRF = None

CHART_NAMES = [
    "Средняя длительность тренировки, мин",
    "Всего тренировок, шт",
    "Активных устройств за 24ч, шт",
    "Устройств в сети, шт",
    "Тренировок по дням (14 дней), шт",
    "Средние калории за тренировку по городам",
    "Тренировок по месяцам, шт",
    "Тренировок по часам суток, шт",
    "Тренировок по городам (7 дней), шт",
    "Число тренировок по типам, шт",
    "Средняя дистанция по городам, км",
    "Тренировок по платформе, шт",
    "Последние тренировки по устройствам",
]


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
        with OP.open(r, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def resolve_chart_ids():
    """Ищем id по имени; неизвестные имена — FAIL в итоге."""
    code, data = req("GET", "/chart/?q=(page_size:500)", auth=True)
    if code != 200:
        sys.exit(f"[charts] не удалось получить список ({code}): {data}")
    by_name = {c["slice_name"]: c["id"] for c in data.get("result", [])}
    resolved = []
    missing = []
    for name in CHART_NAMES:
        cid = by_name.get(name)
        if cid is None:
            missing.append(name)
        else:
            resolved.append((cid, name))
    if missing:
        print("[charts] не найдены:")
        for name in missing:
            print(f"  - {name}")
    return resolved, missing


def main():
    global TOK, CSRF
    code, data = req(
        "POST",
        "/security/login",
        {
            "username": ADMIN_USER,
            "password": ADMIN_PASSWORD,
            "provider": "db",
            "refresh": True,
        },
    )
    if code != 200 or "access_token" not in data:
        sys.exit(f"[auth] ОШИБКА ({code}): {data}")
    TOK = data["access_token"]
    _, c = req("GET", "/security/csrf_token/", auth=True)
    CSRF = c.get("result")

    charts, missing = resolve_chart_ids()
    ok_n = 0
    fail_n = len(missing)

    for cid, expected_name in charts:
        _, ch = req("GET", f"/chart/{cid}", auth=True)
        ch = ch.get("result", {})
        name = ch.get("slice_name") or expected_name
        params = json.loads(ch.get("params") or "{}")
        dsid = ch.get("datasource_id")
        datasource = {"id": dsid, "type": "table"}
        queries0 = dict(params)
        queries0.pop("datasource", None)
        payload = {"datasource": datasource, "queries": [queries0]}
        code, res = req("POST", "/chart/data", payload, auth=True)
        ok = code in (200, 201) and not res.get("errors") and bool(res.get("result"))
        detail = ""
        if not ok:
            fail_n += 1
            errs = res.get("errors") or []
            if errs:
                detail = str(errs[0].get("message", errs[0]))[:180]
            else:
                detail = f"code={code} {json.dumps(res, ensure_ascii=False)[:180]}"
        else:
            ok_n += 1
        print(f"{'OK  ' if ok else 'FAIL'} id={cid} {name}  {detail}")

    for name in missing:
        print(f"FAIL id=? {name}  chart not found")

    total = len(CHART_NAMES)
    print(f"\n=== Итог: {ok_n}/{total} OK, {fail_n} FAIL ===")
    if fail_n:
        sys.exit(1)


if __name__ == "__main__":
    main()
