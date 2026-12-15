from __future__ import annotations

import os
import runpy
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

CH_URL = os.environ.get(
    "CLICKHOUSE_HTTP",
    "http://clickhouse:8123/?user=default&password=clickhouse",
)
SCHEMA = os.environ.get("SUPERSET_CLICKHOUSE_SCHEMA", "fitness")
WAIT_ATTEMPTS = int(os.environ.get("SUPERSET_WAIT_ATTEMPTS", "60"))
WAIT_SLEEP = float(os.environ.get("SUPERSET_WAIT_SLEEP", "2"))


def wait_for_clickhouse_schema() -> None:
    """Ждём, пока generator.ensure_schema создаст MV read-view."""
    query = f"EXISTS TABLE {SCHEMA}.workouts_hourly_mv_read".encode()
    for attempt in range(1, WAIT_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(CH_URL, data=query, method="POST")
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read().decode().strip()
            if body in {"1", "true", "True"}:
                print(f"[bootstrap] ClickHouse schema ready ({SCHEMA}.workouts_hourly_mv_read)")
                return
            print(f"[bootstrap] waiting schema ({attempt}/{WAIT_ATTEMPTS}): exists={body!r}")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[bootstrap] waiting ClickHouse ({attempt}/{WAIT_ATTEMPTS}): {exc}")
        time.sleep(WAIT_SLEEP)
    sys.exit(
        f"[bootstrap] таблица {SCHEMA}.workouts_hourly_mv_read не появилась — "
        "проверьте сервис generator"
    )


def _run(script: str) -> None:
    path = HERE / script
    print(f"\n=== bootstrap: {script} ===")
    runpy.run_path(str(path), run_name="__main__")


def main() -> None:
    wait_for_clickhouse_schema()
    for name in (
        "ensure_db.py",
        "provision_dashboard.py",
        "fix_charts.py",
        "build_dashboard.py",
    ):
        try:
            _run(name)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else (0 if not exc.code else 1)
            if code:
                sys.exit(code)
    print("\n[bootstrap] готово")


if __name__ == "__main__":
    main()
