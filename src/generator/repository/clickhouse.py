from __future__ import annotations

import logging
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

import clickhouse_connect

from generator.config import ClickHouseSettings
from generator.models import City, Device, Workout

from .base import Repository

logger = logging.getLogger(__name__)

_DEVICES_COLUMNS = [
    "device_id",
    "name",
    "platform",
    "model",
    "supports_gps",
    "supports_heart_rate",
]

_CITIES_COLUMNS = [
    "city_id",
    "name",
    "region",
    "country",
    "latitude",
    "longitude",
    "population",
]

_WORKOUTS_COLUMNS = [
    "device_id",
    "city_id",
    "timestamp",
    "duration_seconds",
    "calories",
    "heart_rate",
    "steps",
    "workout_type",
    "is_anomaly",
    "anomaly_kind",
    "distance_m",
]


class ClickHouseRepository(Repository):
    """Пишет данные в ClickHouse через HTTP-интерфейс (клиент clickhouse-connect)."""

    def __init__(self, settings: ClickHouseSettings) -> None:
        self._settings = settings
        self._client: Any | None = None

    def _conn(self) -> Any:
        # Подключаемся к default: целевой database может ещё не существовать.
        if self._client is None:
            self._client = clickhouse_connect.get_client(
                host=self._settings.host,
                port=self._settings.port,
                username=self._settings.user,
                password=self._settings.password,
                database="default",
            )
        return self._client

    def ensure_schema(self) -> None:
        #Создаёт таблицы, MV и read-view, если их ещё нет
        db = self._settings.database
        client = self._conn()
        client.command(f"CREATE DATABASE IF NOT EXISTS {db}")
        client.command(
            f"""
            CREATE TABLE IF NOT EXISTS {db}.devices (
                device_id UInt32,
                name String,
                platform String,
                model String,
                supports_gps UInt8,
                supports_heart_rate UInt8
            ) ENGINE = MergeTree
            ORDER BY device_id
            """
        )
        client.command(
            f"""
            CREATE TABLE IF NOT EXISTS {db}.cities (
                city_id UInt32,
                name String,
                region String,
                country String,
                latitude Float64,
                longitude Float64,
                population UInt32
            ) ENGINE = MergeTree
            ORDER BY city_id
            """
        )
        client.command(
            f"""
            CREATE TABLE IF NOT EXISTS {db}.workouts (
                device_id UInt32,
                city_id UInt32,
                timestamp DateTime64(3, 'UTC'),
                duration_seconds UInt32,
                calories Float64,
                heart_rate UInt16,
                steps UInt32,
                workout_type String,
                is_anomaly UInt8,
                anomaly_kind String,
                distance_m Float64
            ) ENGINE = MergeTree
            PARTITION BY toYYYYMM(timestamp)
            ORDER BY (device_id, timestamp)
            """
        )
        # Real-time агрегаты: State пишутся MV при каждом INSERT в workouts.
        client.command(
            f"""
            CREATE TABLE IF NOT EXISTS {db}.workouts_hourly_agg (
                ts DateTime('UTC'),
                city_id UInt32,
                hour UInt8,
                avg_hr AggregateFunction(avg, Float64),
                sum_calories AggregateFunction(sum, Float64),
                sum_anomalies AggregateFunction(sum, UInt64),
                n AggregateFunction(count, UInt64)
            ) ENGINE = AggregatingMergeTree
            PARTITION BY toYYYYMM(ts)
            ORDER BY (city_id, ts, hour)
            """
        )
        client.command(
            f"""
            CREATE MATERIALIZED VIEW IF NOT EXISTS {db}.workouts_hourly_mv
            TO {db}.workouts_hourly_agg
            AS
            SELECT
                toStartOfHour(toDateTime(timestamp, 'UTC')) AS ts,
                city_id,
                toUInt8(toHour(toDateTime(timestamp, 'UTC'))) AS hour,
                avgState(toFloat64(heart_rate)) AS avg_hr,
                sumState(calories) AS sum_calories,
                sumState(toUInt64(is_anomaly)) AS sum_anomalies,
                countState() AS n
            FROM {db}.workouts
            GROUP BY ts, city_id, hour
            """
        )
        # Read-модель для BI: Merge-комбинаторы + имя города.
        client.command(
            f"""
            CREATE OR REPLACE VIEW {db}.workouts_hourly_mv_read AS
            SELECT
                a.ts AS ts,
                a.city_id AS city_id,
                c.name AS city,
                a.hour AS hour,
                avgMerge(a.avg_hr) AS avg_hr,
                sumMerge(a.sum_calories) AS sum_calories,
                sumMerge(a.sum_anomalies) AS anomalies,
                countMerge(a.n) AS n
            FROM {db}.workouts_hourly_agg AS a
            LEFT JOIN {db}.cities AS c ON a.city_id = c.city_id
            GROUP BY a.ts, a.city_id, c.name, a.hour
            """
        )

    def upsert_devices(self, devices: list[Device]) -> None:
        db = self._settings.database
        # MergeTree копит дубликаты при повторных стартах — перезаписываем справочник.
        self._conn().command(f"TRUNCATE TABLE IF EXISTS {db}.devices")
        rows = [
            (
                d.device_id,
                d.name,
                d.platform,
                d.model,
                int(d.supports_gps),
                int(d.supports_heart_rate),
            )
            for d in devices
        ]
        if rows:
            self._conn().insert(
                f"{db}.devices",
                rows,
                column_names=_DEVICES_COLUMNS,
            )

    def upsert_cities(self, cities: list[City]) -> None:
        db = self._settings.database
        # Как и devices: MergeTree копит дубликаты city_id при рестартах → JOIN ×N.
        self._conn().command(f"TRUNCATE TABLE IF EXISTS {db}.cities")
        rows = [
            (
                c.city_id,
                c.name,
                c.region,
                c.country,
                c.latitude,
                c.longitude,
                c.population,
            )
            for c in cities
        ]
        if rows:
            self._conn().insert(
                f"{db}.cities",
                rows,
                column_names=_CITIES_COLUMNS,
            )

    def insert_workouts(self, workouts: list[Workout]) -> None:
        rows = [
            (
                w.device_id,
                w.city_id,
                w.timestamp,
                w.duration_seconds,
                w.calories,
                w.heart_rate,
                w.steps,
                w.workout_type.value,
                int(w.is_anomaly),
                w.anomaly_kind,
                w.distance_m,
            )
            for w in workouts
        ]
        if rows:
            self._conn().insert(
                f"{self._settings.database}.workouts",
                rows,
                column_names=_WORKOUTS_COLUMNS,
            )

    def workout_history_days(self) -> float:
        db = self._settings.database
        result = self._conn().query(
            f"SELECT dateDiff('day', min(timestamp), max(timestamp)) "
            f"FROM {db}.workouts"
        )
        if not result.result_rows or result.result_rows[0][0] is None:
            return 0.0
        return float(result.result_rows[0][0])

    def workouts_on_day(self, day) -> int:
        db = self._settings.database
        start = day if getattr(day, "tzinfo", None) else day.replace(tzinfo=UTC)
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        s = start.strftime("%Y-%m-%d %H:%M:%S")
        e = end.strftime("%Y-%m-%d %H:%M:%S")
        result = self._conn().query(
            f"SELECT count() FROM {db}.workouts "
            f"WHERE timestamp >= toDateTime64('{s}', 3, 'UTC') "
            f"AND timestamp < toDateTime64('{e}', 3, 'UTC')"
        )
        if not result.result_rows:
            return 0
        return int(result.result_rows[0][0] or 0)

    def earliest_workout(self) -> datetime | None:
        db = self._settings.database
        try:
            result = self._conn().query(
                f"SELECT min(timestamp) FROM {db}.workouts"
            )
        except Exception as exc:
            logger.debug("earliest_workout: %s", exc)
            return None
        if not result.result_rows or result.result_rows[0][0] is None:
            return None
        value = result.result_rows[0][0]
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=UTC)
        return None

    def is_ready(self) -> bool:
        # HTTP GET /ping → 200
        url = f"http://{self._settings.host}:{self._settings.port}/ping"
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                return int(getattr(resp, "status", 0) or 0) == 200
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.debug("ClickHouse ping fail: %s", exc)
            return False
