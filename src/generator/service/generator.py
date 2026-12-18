from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from generator.config import Settings
from generator.generation.fitness import BatchGenerator
from generator.generation.seasonality import diurnal_factor
from generator.models import Workout
from generator.repository.base import Repository
from generator.retry import RetryError, RetryPolicy

Clock = Callable[[], datetime]

logger = logging.getLogger(__name__)

# Все 24 часа: diurnal_factor даёт ночь реже, день/вечер чаще.
_HISTORY_HOURS = tuple(range(24))


def utc_now() -> datetime:
    return datetime.now(UTC)


class GeneratorService:

    def __init__(
        self,
        *,
        settings: Settings,
        batch_generator: BatchGenerator,
        repository: Repository,
        retry: RetryPolicy,
        stop_event: threading.Event,
        clock: Clock = utc_now,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._batch_generator = batch_generator
        self._repository = repository
        self._retry = retry
        self._stop_event = stop_event
        self._clock = clock
        self._sleep = sleep
        self._buffer: list[list[Workout]] = []
        self._phase_batch_size = settings.generator.batch_size
        self._phase_interval = settings.generator.interval_seconds

    def run(self) -> None:
        self._wait_ready_with_buffer()
        logger.info("Инициализация схемы и справочников...")
        self._repository.ensure_schema()
        self._write_reference_data()
        self._flush_buffer()
        self._seed_history_if_enabled()

        mode = self._settings.generator.mode
        try:
            if mode in ("auto", "burst"):
                self._run_burst_phase()
            if self._stop_event.is_set():
                return
            if mode in ("auto", "normal"):
                self._enter_normal_phase()
                while not self._stop_event.is_set():
                    self._produce_and_store_batch()
        except RetryError as exc:
            logger.error("Запись данных не удалась: %s", exc)
        finally:
            logger.info("Генератор остановлен.")

    def run_once(self) -> None:
        self._wait_ready_with_buffer()
        logger.info("Инициализация схемы и справочников...")
        self._repository.ensure_schema()
        self._write_reference_data()
        self._flush_buffer()
        self._seed_history_if_enabled()
        self._enter_normal_phase()
        self._produce_and_store_batch()
        logger.info("Один батч записан, завершение.")

    def _history_enabled(self) -> bool:
        gen = self._settings.generator
        return gen.history_start_date is not None or gen.history_days > 0

    def _seed_history_if_enabled(self) -> None:
        if not self._history_enabled():
            return
        self._backfill_history()
        self._backfill_recent_days()

    def _write_reference_data(self) -> None:
        devices = self._batch_generator.devices
        cities = self._batch_generator.cities
        self._retry.execute(lambda: self._repository.upsert_devices(devices))
        self._retry.execute(lambda: self._repository.upsert_cities(cities))

    def _wait_ready_with_buffer(self) -> None:
        """Пока ClickHouse не ответит HTTP 200 — копим батчи в памяти."""
        gen = self._settings.generator
        if self._repository.is_ready():
            logger.info("ClickHouse готов (HTTP 200)")
            return

        logger.warning(
            "ClickHouse ещё не отвечает 200 — буферизация до %.0fs "
            "(опрос каждые %.1fs)",
            gen.wait_ready_timeout_seconds,
            gen.wait_ready_poll_seconds,
        )
        deadline = time.monotonic() + gen.wait_ready_timeout_seconds
        while not self._stop_event.is_set():
            if self._repository.is_ready():
                logger.info(
                    "ClickHouse готов (HTTP 200); в буфере %d батчей",
                    len(self._buffer),
                )
                return
            if time.monotonic() >= deadline:
                raise RetryError(
                    "ClickHouse не ответил HTTP 200 за "
                    f"{gen.wait_ready_timeout_seconds:.0f}s"
                )
            batch = self._batch_generator.generate_batch(
                self._clock(), gen.batch_size
            )
            self._buffer.append(batch)
            while len(self._buffer) > gen.buffer_max_batches:
                dropped = self._buffer.pop(0)
                logger.warning(
                    "Буфер переполнен — отброшен батч из %d записей",
                    len(dropped),
                )
            self._sleep(gen.wait_ready_poll_seconds)

    def _flush_buffer(self) -> None:
        if not self._buffer:
            return
        total = 0
        for batch in self._buffer:
            self._retry.execute(
                lambda b=batch: self._repository.insert_workouts(b)
            )
            total += len(batch)
        logger.info("Сброс буфера: %d записей (%d батчей)", total, len(self._buffer))
        self._buffer.clear()

    def _backfill_history(self) -> None:
        """Сидирует историю с history_start (по умолчанию 2025-01-01)."""
        gen = self._settings.generator
        now = self._clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)

        start_date = gen.history_start_date
        if start_date is not None:
            start = datetime(
                start_date.year,
                start_date.month,
                start_date.day,
                tzinfo=UTC,
            )
        elif gen.history_days > 0:
            start = (now - timedelta(days=gen.history_days)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        else:
            return

        earliest = self._repository.earliest_workout()
        if earliest is not None and earliest <= start + timedelta(days=1):
            logger.info(
                "История уже покрывает %s (earliest=%s), backfill пропущен",
                start.date().isoformat(),
                earliest.isoformat(),
            )
            return

        per_stamp = gen.history_batch_size
        total = 0
        day = start
        # каждый 2-й день × 24 часа — покрытие суток без дыр на часовом графике
        while day.date() < now.date() and not self._stop_event.is_set():
            for hour in _HISTORY_HOURS:
                at = day.replace(hour=hour, minute=0, second=0, microsecond=0)
                # [-1;1] → [0.35;1.0]: ночь реже, день/вечер чаще
                mult = 0.35 + 0.325 * (diurnal_factor(at) + 1.0)
                n = max(2, int(per_stamp * mult * 0.55))
                batch = self._batch_generator.generate_batch(at, n)
                self._retry.execute(
                    lambda b=batch: self._repository.insert_workouts(b)
                )
                total += len(batch)
            day += timedelta(days=2)

        logger.info(
            "Backfill истории: %d записей с %s по %s",
            total,
            start.date().isoformat(),
            now.date().isoformat(),
        )

    def _backfill_recent_days(self) -> None:
        """Плотный ряд за последние 16 суток (каждый день) для дневных графиков.

        Годовая история сидится через день — на графике «по дням»
        получаются дыры. Здесь дозаполняем недавние даты, пропуская сутки,
        которые уже достаточно плотные (live или прошлый backfill).
        """
        recent_days = 16
        # не трогаем сегодня/вчера — их забивает live-генератор
        skip_recent = 2
        per_stamp = max(30, self._settings.generator.history_batch_size)
        now = self._clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)

        total = 0
        for day_offset in range(recent_days, skip_recent, -1):
            if self._stop_event.is_set():
                break
            day = (now - timedelta(days=day_offset)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            # если за сутки уже много точек — не дублируем
            if self._repository.workouts_on_day(day) >= per_stamp * len(
                _HISTORY_HOURS
            ):
                continue
            for hour in _HISTORY_HOURS:
                at = day.replace(hour=hour)
                mult = 0.35 + 0.325 * (diurnal_factor(at) + 1.0)
                n = max(2, int(per_stamp * mult * 0.55))
                batch = self._batch_generator.generate_batch(at, n)
                self._retry.execute(
                    lambda b=batch: self._repository.insert_workouts(b)
                )
                total += len(batch)
        if total:
            logger.info(
                "Backfill недавних дней: +%d записей за %d суток",
                total,
                recent_days - skip_recent,
            )

    def _run_burst_phase(self) -> None:
        gen = self._settings.generator
        if gen.burst_duration_seconds <= 0:
            logger.info("Burst пропущен (duration=0)")
            return

        self._phase_batch_size = gen.burst_batch_size
        self._phase_interval = gen.burst_interval_seconds()
        target_rpm = gen.burst_target_rpm
        logger.info(
            "BURST: batch=%d, interval=%.3fs, цель ≈%d записей/мин, длительность %.0fs",
            self._phase_batch_size,
            self._phase_interval,
            target_rpm,
            gen.burst_duration_seconds,
        )

        started = time.monotonic()
        written = 0
        batches = 0
        while not self._stop_event.is_set():
            elapsed = time.monotonic() - started
            if elapsed >= gen.burst_duration_seconds:
                break
            n = self._produce_and_store_batch()
            written += n
            batches += 1

        elapsed = max(1e-6, time.monotonic() - started)
        rpm = written * 60.0 / elapsed
        logger.info(
            "BURST завершён: %d записей / %d батчей за %.1fs → ≈%.0f записей/мин "
            "(цель %d). Лимиты: упирается в CPU генерации, сеть HTTP INSERT "
            "и MergeTree; при росте batch_size дальше выигрыш падает из-за "
            "сериализации строк и нагрузки на ClickHouse.",
            written,
            batches,
            elapsed,
            rpm,
            target_rpm,
        )

    def _enter_normal_phase(self) -> None:
        gen = self._settings.generator
        self._phase_batch_size = gen.batch_size
        self._phase_interval = gen.normal_interval_seconds()
        stations = max(1, gen.device_instances)
        rps = (
            self._phase_batch_size / self._phase_interval
            if self._phase_interval > 0
            else float("inf")
        )
        per_station = rps / stations
        logger.info(
            "NORMAL: batch=%d, interval=%.3fs → ≈%.2f зап/с "
            "(%.4f зап/с на станцию, потолок %.2f). Контраст с burst: "
            "меньший batch_size и троттлинг ≤1 зап/с/станция.",
            self._phase_batch_size,
            self._phase_interval,
            rps,
            per_station,
            gen.max_per_station_rps,
        )

    def _produce_and_store_batch(self) -> int:
        started = time.monotonic()
        batch = self._batch_generator.generate_batch(
            self._clock(), self._phase_batch_size
        )
        if not self._repository.is_ready():
            self._buffer.append(batch)
            while len(self._buffer) > self._settings.generator.buffer_max_batches:
                self._buffer.pop(0)
            logger.warning(
                "ClickHouse не 200 — батч в буфер (%d)", len(self._buffer)
            )
            self._sleep(self._settings.generator.wait_ready_poll_seconds)
            return len(batch)

        if self._buffer:
            self._flush_buffer()
        self._retry.execute(lambda: self._repository.insert_workouts(batch))

        anomalies = sum(1 for w in batch if w.is_anomaly)
        logger.debug(
            "Записано %d тренировок (аномалий: %d)", len(batch), anomalies
        )
        self._sleep(self._remaining(started))
        return len(batch)

    def _remaining(self, started: float) -> float:
        elapsed = time.monotonic() - started
        return max(0.0, self._phase_interval - elapsed)


def build_service(
    *,
    settings: Settings,
    batch_generator: BatchGenerator,
    repository: Repository,
    stop_event: threading.Event,
) -> GeneratorService:
    retry = RetryPolicy(
        max_attempts=settings.generator.retry_max_attempts,
        base_delay=settings.generator.retry_base_delay_seconds,
        max_delay=settings.generator.retry_max_delay_seconds,
        backoff_factor=settings.generator.retry_backoff_factor,
        seed=settings.generator.seed,
    )
    return GeneratorService(
        settings=settings,
        batch_generator=batch_generator,
        repository=repository,
        retry=retry,
        stop_event=stop_event,
    )
