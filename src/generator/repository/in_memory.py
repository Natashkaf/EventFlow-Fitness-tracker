from __future__ import annotations

from datetime import datetime, timedelta

from generator.models import City, Device, Workout


class InMemoryRepository:

    def __init__(self) -> None:
        self.devices: list[Device] = []
        self.cities: list[City] = []
        self.workouts: list[Workout] = []
        self.ready: bool = True

    def ensure_schema(self) -> None: ...

    def upsert_devices(self, devices: list[Device]) -> None:
        by_id = {d.device_id: d for d in self.devices}
        for device in devices:
            by_id[device.device_id] = device
        self.devices = sorted(by_id.values(), key=lambda d: d.device_id)

    def upsert_cities(self, cities: list[City]) -> None:
        by_id = {c.city_id: c for c in self.cities}
        for city in cities:
            by_id[city.city_id] = city
        self.cities = sorted(by_id.values(), key=lambda c: c.city_id)

    def insert_workouts(self, workouts: list[Workout]) -> None:
        self.workouts.extend(workouts)

    def workout_history_days(self) -> float:
        if len(self.workouts) < 2:
            return 0.0
        stamps = [w.timestamp for w in self.workouts]
        return max(0.0, (max(stamps) - min(stamps)).total_seconds() / 86400.0)

    def workouts_on_day(self, day) -> int:
        start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        return sum(1 for w in self.workouts if start <= w.timestamp < end)

    def earliest_workout(self) -> datetime | None:
        if not self.workouts:
            return None
        return min(w.timestamp for w in self.workouts)

    def is_ready(self) -> bool:
        return self.ready