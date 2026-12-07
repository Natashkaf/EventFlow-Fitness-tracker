from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("SUPERSET_BASE", "http://localhost:8088/api/v1")
ADMIN_USER = os.environ.get("SUPERSET_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("SUPERSET_ADMIN_PASSWORD", "admin")
DB_NAME = os.environ.get("SUPERSET_CLICKHOUSE_DB_NAME", "EventFlow ClickHouse")
URI = os.environ.get(
    "SUPERSET_CLICKHOUSE_URI",
    "clickhousedb://default:clickhouse@clickhouse:8123/fitness",
)
WAIT_ATTEMPTS = int(os.environ.get("SUPERSET_WAIT_ATTEMPTS", "60"))
WAIT_SLEEP = float(os.environ.get("SUPERSET_WAIT_SLEEP", "2"))

_OPENER = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)
TOKEN: str | None = None
CSRF: str | None = None


def _headers() -> dict[str, str]:
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    if CSRF:
        h["X-CSRFToken"] = CSRF
        h["Referer"] = BASE.rsplit("/api/v1", 1)[0] or "http://localhost:8088"
    return h


def _req(method: str, path: str, data: dict | None = None) -> tuple[int, dict]:
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(
        BASE + path, data=body, headers=_headers(), method=method
    )
    try:
        with _OPENER.open(request, timeout=40) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode() or "{}")
        except Exception:
            err = {"raw": str(exc)}
        return exc.code, err
    except urllib.error.URLError as exc:
        return 0, {"raw": str(exc.reason)}


def wait_and_login() -> None:
    global TOKEN, CSRF
    last: dict | int | None = None
    for attempt in range(1, WAIT_ATTEMPTS + 1):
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
        last = data if code != 200 else None
        if code == 200 and "access_token" in data:
            TOKEN = data["access_token"]
            _, csrf_data = _req("GET", "/security/csrf_token/")
            CSRF = csrf_data.get("result") if isinstance(csrf_data, dict) else None
            print(f"[ensure_db] auth ok (attempt {attempt}), csrf={bool(CSRF)}")
            return
        print(f"[ensure_db] waiting for Superset login ({attempt}/{WAIT_ATTEMPTS}) code={code}")
        time.sleep(WAIT_SLEEP)
    sys.exit(f"[ensure_db] login failed after {WAIT_ATTEMPTS} attempts: {last}")


def find_database_id() -> int | None:
    code, data = _req("GET", "/database/?q=(page_size:100)")
    if code != 200:
        sys.exit(f"[ensure_db] list databases failed: {code} {data}")
    for row in data.get("result", []):
        if row.get("database_name") == DB_NAME:
            return int(row["id"])
    return None


def create_database() -> int:
    payload = {
        "database_name": DB_NAME,
        "sqlalchemy_uri": URI,
        "expose_in_sqllab": True,
        "allow_ctas": True,
        "allow_cvas": True,
        "allow_dml": False,
        "allow_run_async": False,
        "configuration_method": "sqlalchemy_form",
    }
    code, data = _req("POST", "/database/", payload)
    if code not in (200, 201):
        sys.exit(f"[ensure_db] create database failed: {code} {data}")
    new_id = data.get("id") or data.get("result", {}).get("id")
    if not new_id:
        sys.exit(f"[ensure_db] create database: нет id в ответе: {data}")
    print(f"[ensure_db] создано подключение '{DB_NAME}' id={new_id}: {URI}")
    return int(new_id)


def main() -> None:
    wait_and_login()
    existing = find_database_id()
    if existing is not None:
        print(f"[ensure_db] подключение '{DB_NAME}' уже есть (id={existing})")
        return
    create_database()


if __name__ == "__main__":
    main()
