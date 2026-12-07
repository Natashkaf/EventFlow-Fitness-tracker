from __future__ import annotations  # храним аннотации как строки, а не вычисляем их сразу
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ClickHouseSettings(BaseSettings):
    # настройки поведения модели подключения к бд
    model_config = SettingsConfigDict(
        env_prefix="CLICKHOUSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )
    # поля класса
    host: str = Field(default="localhost")
    port: int = Field(default=8123, ge=1, le=65535)
    database: str = Field(default="fitness")
    user: str = Field(default="default")
    password: str = Field(default="")


class GeneratorSettings(BaseSettings):

    model_config = SettingsConfigDict(
        env_prefix="GENERATOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # интенсивность live-режима (после burst / в mode=normal)
    batch_size: int = Field(default=100, ge=1, description="записей в одном батче")
    interval_seconds: float = Field(
        default=1.0, ge=0.0, description="Пауза между батчами, секунды"
    )
    seed: int = Field(default=42, description="Seed для воспроизводимости генерации")

    anomaly_probability: float = Field(
        default=0.02, ge=0.0, le=1.0, description="Вероятность аномалии на запись"
    )
    anomaly_strength: float = Field(
        default=3.0, ge=0.0, description="Множитель силы аномалии"
    )

    # История: с фиксированной даты .
    history_start: str = Field(
        default="2025-01-01",
        description="Дата начала backfill (YYYY-MM-DD); пусто = только history_days",
    )
    history_days: int = Field(
        default=0,
        ge=0,
        description="Fallback: дней назад, если history_start пуст (0 = выкл.)",
    )
    history_batch_size: int = Field(
        default=20, ge=1, description="Записей на одну историческую метку времени"
    )

    # Режим интенсивности: auto = burst → normal; burst/normal — только фаза.
    mode: str = Field(
        default="auto",
        description="auto | burst | normal — контраст нагрузки через CLI/env",
    )
    # Burst: целевая интенсивность ~100k записей/мин, крупный batch_size.
    burst_batch_size: int = Field(
        default=5000, ge=1, description="Размер батча в фазе нагрузки"
    )
    burst_target_rpm: int = Field(
        default=100_000,
        ge=1,
        description="Целевая скорость burst, записей/мин",
    )
    burst_duration_seconds: float = Field(
        default=60.0,
        ge=0.0,
        description="Длительность фазы нагрузки (0 = пропуск)",
    )
    # После нагрузки: ≤1 запись/сек на устройство
    max_per_station_rps: float = Field(
        default=1.0,
        ge=0.0,
        description="Потолок записей/сек на одно устройство в normal",
    )

    # Ожидание ClickHouse HTTP 200 + буфер.
    wait_ready_timeout_seconds: float = Field(default=180.0, ge=0.0)
    wait_ready_poll_seconds: float = Field(default=1.0, ge=0.1)
    buffer_max_batches: int = Field(
        default=50, ge=1, description="Макс. батчей в памяти, пока CH не 200"
    )

    # справочник устройств
    devices: str = Field(
        default="ios, android, web, watch", description="устройства через запятую"
    )
    # Сколько уникальных device_id симулировать (типы из devices ротируются).
    device_instances: int = Field(
        default=1200, ge=1, description="Число устройств (не типов) в генераторе"
    )
    # Доля устройств «в сети» в 5-минутном слоте (с суточной модуляцией).
    online_probability: float = Field(
        default=0.62, ge=0.0, le=1.0, description="Базовая вероятность онлайн"
    )
    # справочник городов
    cities: str = Field(
        default="Vladivostok,Moscow,Kazan,Sochi,Irkutsk",
        description="Города пользователей через запятую",
    )
    # логирование
    log_level: str = Field(default="INFO", description="Уровень логирования")

    # --- Retry: устойчивость к отказам БД
    retry_max_attempts: int = Field(default=5, ge=1)
    retry_base_delay_seconds: float = Field(default=0.5, ge=0.0)
    retry_max_delay_seconds: float = Field(default=30.0, ge=0.0)
    retry_backoff_factor: float = Field(default=2.0, ge=1.0)

    @field_validator("mode")
    @classmethod
    def _normalize_mode(cls, value: str) -> str:
        mode = (value or "auto").strip().lower()
        if mode not in {"auto", "burst", "normal"}:
            raise ValueError("mode must be auto|burst|normal")
        return mode

    @property
    def city_list(self) -> list[str]:
        """Города как список (env хранит их строкой через запятую)."""
        return [c.strip() for c in self.cities.split(",") if c.strip()]

    @property
    def device_list(self) -> list[str]:
        # устройства как список
        return [d.strip() for d in self.devices.split(",") if d.strip()]

    @property
    def history_start_date(self) -> date | None:
        raw = (self.history_start or "").strip()
        if not raw:
            return None
        return date.fromisoformat(raw)

    def burst_interval_seconds(self) -> float:
        """Интервал батча для достижения target RPM."""
        rpm = max(1, self.burst_target_rpm)
        return max(0.0, self.burst_batch_size * 60.0 / rpm)

    def normal_interval_seconds(self) -> float:
        """Интервал с учётом потолка ≤ max_per_station_rps на устройство."""
        stations = max(1, self.device_instances)
        cap_rps = stations * max(0.0, self.max_per_station_rps)
        if cap_rps <= 0:
            return self.interval_seconds
        min_interval = self.batch_size / cap_rps
        return max(self.interval_seconds, min_interval)


@dataclass(frozen=True, slots=True)
class Settings:
    """Единая точка доступа к конфигурации всего генератора."""

    generator: GeneratorSettings
    clickhouse: ClickHouseSettings


@lru_cache
def get_settings() -> Settings:
    """Возвращает синглтон настроек (кэшируется в рамках процесса)."""
    return Settings(generator=GeneratorSettings(), clickhouse=ClickHouseSettings())
