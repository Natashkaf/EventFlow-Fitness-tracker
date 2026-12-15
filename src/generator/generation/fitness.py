"""Генератор тренировок для одного устройства."""

from __future__ import annotations

import random
from datetime import datetime

from generator.generation.catalog import CityCatalog, DeviceCatalog
from generator.models import City, Device, Workout, WorkoutType

from .anomalies import AnomalyKind, AnomalyPolicy
from .metrics import (
    DeviceProfile,
    DurationSampler,
    MetricSampler,
    StepsSampler,
    HeartRateSampler,
    CaloriesSampler,
    WorkoutContext,
)
from .seasonality import diurnal_factor


class WorkoutGenerator:

    def __init__(
            self,
            device: Device,
            profile: DeviceProfile,
            home_city: City | None,
            anomaly_policy: AnomalyPolicy,
            rng: random.Random,
    ) -> None:
        self._device = device
        self._home_city = home_city
        self._rng = rng
        self._anomaly_policy = anomaly_policy
        self._duration: MetricSampler = DurationSampler(profile)
        self._steps: MetricSampler = StepsSampler(profile)
        self._heart_rate: MetricSampler = HeartRateSampler(profile)
        self._calories: MetricSampler = CaloriesSampler(profile)

    @property
    def device(self) -> Device:
        return self._device

    def generate(self, at: datetime) -> Workout:
        rng = self._rng
        # Неравномерный спрос по типам (иначе все столбцы на графике одинаковые).
        types = list(WorkoutType)
        weights = [3.0, 2.2, 1.3, 2.0, 1.6, 1.9]  # running…hiit
        workout_type = rng.choices(types, weights=weights, k=1)[0]
        # HIIT/бег чаще «срывают» сенсор, йога — реже.
        anom_mult = {
            WorkoutType.HIIT: 1.9,
            WorkoutType.RUNNING: 1.5,
            WorkoutType.CYCLING: 1.1,
            WorkoutType.STRENGTH: 1.0,
            WorkoutType.SWIMMING: 0.85,
            WorkoutType.YOGA: 0.45,
        }[workout_type]
        anomaly = self._anomaly_policy.decide(probability_mult=anom_mult)
        # Устройство «живёт» в одном городе — иначе фильтр Город не меняет KPI.
        city = self._home_city

        ctx = WorkoutContext(at=at, duration_seconds=0, workout_type=workout_type)
        duration = self._duration.sample(ctx, rng)
        duration = self._apply_duration_anomaly(duration, anomaly)

        ctx = WorkoutContext(at=at, duration_seconds=int(duration), workout_type=workout_type)
        steps = self._apply_steps_anomaly(self._steps.sample(ctx, rng), anomaly)
        heart_rate = self._apply_heart_rate_anomaly(self._heart_rate.sample(ctx, rng), anomaly)
        calories = self._apply_calories_anomaly(self._calories.sample(ctx, rng), anomaly)
        # Климат/ритм города слегка меняет ккал/мин (для графика интенсивности).
        city_kcal = {
            "Moscow": 1.06,
            "Kazan": 1.0,
            "Sochi": 0.9,
            "Irkutsk": 1.12,
            "Vladivostok": 0.95,
        }.get(city.name if city else "", 1.0)
        calories = round(calories * city_kcal, 1)

        if workout_type in (WorkoutType.RUNNING, WorkoutType.CYCLING, WorkoutType.SWIMMING):
            speed = {
                WorkoutType.RUNNING: 2.8,
                WorkoutType.CYCLING: 6.5,
                WorkoutType.SWIMMING: 1.2,
            }[workout_type]
            distance = round(duration * speed * rng.uniform(0.85, 1.15), 1)
        else:
            distance = 0.0

        return Workout(
            device_id=self._device.device_id,
            city_id=city.city_id if city else 0,
            timestamp=at,
            workout_type=workout_type,
            duration_seconds=int(duration),
            steps=int(steps),
            heart_rate=int(heart_rate),
            calories=calories,
            is_anomaly=anomaly is not None,
            anomaly_kind=anomaly.value if anomaly else "none",
            distance_m=distance,
        )

    def _apply_duration_anomaly(
            self, value: float, anomaly: AnomalyKind | None
    ) -> float:
        strength = self._anomaly_policy.strength
        if anomaly == AnomalyKind.INCREASED_ACTIVITY:
            return round(value * strength, 0)
        return value

    def _apply_steps_anomaly(
            self, value: float, anomaly: AnomalyKind | None
    ) -> float:
        strength = self._anomaly_policy.strength
        if anomaly == AnomalyKind.HIGH_STEPS:
            value = round(value * strength, 0)
        # UInt32 в ClickHouse — не допускаем отрицательные / overflow.
        return max(0.0, min(value, 4_000_000_000.0))

    def _apply_heart_rate_anomaly(
            self, value: float, anomaly: AnomalyKind | None
    ) -> float:
        strength = self._anomaly_policy.strength
        if anomaly == AnomalyKind.HIGH_HEART:
            value = round(value * strength, 0)
        return max(40.0, min(value, 220.0))

    def _apply_calories_anomaly(
            self, value: float, anomaly: AnomalyKind | None
    ) -> float:
        strength = self._anomaly_policy.strength
        if anomaly == AnomalyKind.HIGH_CALORIES:
            value = round(value * strength, 1)
        return max(0.0, value)


class BatchGenerator:

    def __init__(
        self,
        catalog: DeviceCatalog,
        city_catalog: CityCatalog,
        seed: int,
        anomaly_policy: AnomalyPolicy,
        *,
        online_probability: float = 1.0,
    ) -> None:
        self._city_catalog = city_catalog
        self._seed = seed
        self._online_probability = online_probability
        self._rng = random.Random(seed)
        cities = city_catalog.cities()
        devices = catalog.devices()
        homes = self._assign_home_cities(devices, cities, self._rng)
        self._per_device = [
            WorkoutGenerator(
                d,
                catalog.profile_for(d),
                home,
                anomaly_policy,
                self._rng,
            )
            for d, home in zip(devices, homes, strict=True)
        ]

    @staticmethod
    def _assign_home_cities(
        devices: list[Device], cities: list[City], rng: random.Random
    ) -> list[City | None]:
        """Сначала минимум на каждый город, остаток — по населению.

        Чистый weighted choice отдавал ~80% Москве → в Сочи 0–1 устройство
        и KPI «в сети» по городу выглядел нереально.
        """
        if not cities:
            return [None] * len(devices)
        n, k = len(devices), len(cities)
        # Гарантия: у маленького города тоже есть парк устройств.
        floor_each = max(3, n // (k + 2))
        floor_each = min(floor_each, n // k)
        assigned: list[City] = []
        for city in cities:
            assigned.extend([city] * floor_each)
        remaining = n - len(assigned)
        if remaining > 0:
            weights = [max(1, c.population) for c in cities]
            assigned.extend(rng.choices(cities, weights=weights, k=remaining))
        rng.shuffle(assigned)
        return assigned[:n]

    def _slot_online_chance(self, at: datetime) -> float:
        """Вечерний пик онлайн, ночь — меньше."""
        # diurnal_factor: [-1, 1] → множитель [0.45, 1.15]
        mult = 0.8 + 0.35 * diurnal_factor(at)
        return min(1.0, max(0.05, self._online_probability * mult))

    def _is_online(self, device_id: int, at: datetime) -> bool:
        # Стабильно внутри 5-мин слота, иначе за 2 мин KPI снова = все устройства.
        slot = int(at.timestamp()) // 300
        rng = random.Random(f"{self._seed}:{device_id}:{slot}")
        return rng.random() < self._slot_online_chance(at)

    @property
    def devices(self) -> list[Device]:
        return [g.device for g in self._per_device]

    @property
    def cities(self) -> list[City]:
        return self._city_catalog.cities()

    def generate_batch(self, at: datetime, size: int) -> list[Workout]:
        if not self._per_device:
            return []
        online = [g for g in self._per_device if self._is_online(g.device.device_id, at)]
        # В каждом городе с парком устройств всегда кто-то «в сети»
        # (иначе KPI по Сочи/Иркутску часто 0–1 при малом N).
        by_city: dict[int, list[WorkoutGenerator]] = {}
        for g in self._per_device:
            if g._home_city is None:
                continue
            by_city.setdefault(g._home_city.city_id, []).append(g)
        online_set = set(id(g) for g in online)
        for gens in by_city.values():
            active = [g for g in gens if id(g) in online_set]
            # Минимум ~20% парка города онлайн — без «Сочи = 0».
            want = min(len(gens), max(2, int(round(len(gens) * 0.20))))
            if len(active) >= want:
                continue
            offline = [g for g in gens if id(g) not in online_set]
            self._rng.shuffle(offline)
            for g in offline[: want - len(active)]:
                online.append(g)
                online_set.add(id(g))
        if not online:
            online = [self._rng.choice(self._per_device)]
        return [self._rng.choice(online).generate(at) for _ in range(size)]