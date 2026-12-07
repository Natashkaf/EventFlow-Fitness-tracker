from __future__ import annotations

from datetime import datetime
from typing import Protocol

from generator.models import City, Device, Workout


class Repository(Protocol):

    def ensure_schema(self) -> None: ...

    def upsert_devices(self, devices: list[Device]) -> None: ...

    def upsert_cities(self, cities: list[City]) -> None: ...

    def insert_workouts(self, workouts: list[Workout]) -> None: ...

    def workout_history_days(self) -> float:
        """Разброс timestamp в днях (0 если пусто)."""
        ...

    def workouts_on_day(self, day) -> int:
        """Число тренировок за календарные сутки ``day`` (UTC)."""
        ...

    def earliest_workout(self) -> datetime | None:
        """Минимальный timestamp тренировки (UTC) или None."""
        ...

    def is_ready(self) -> bool:
        """True, если хранилище отвечает (для CH — HTTP /ping == 200)."""
        ...
