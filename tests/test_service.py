"""Тесты сервиса генерации: цикл, graceful shutdown, обработка отказов БД."""

import random
import threading
import time
from datetime import UTC, datetime

import pytest

from generator.config import ClickHouseSettings, GeneratorSettings, Settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation import CityCatalog, DeviceCatalog
from generator.generation import BatchGenerator
from generator.repository.in_memory import InMemoryRepository
from generator.retry import RetryError, RetryPolicy
from generator.service.generator import GeneratorService

_AT = datetime(2024, 6, 15, 12, 0, 0, tzinfo=UTC)


def _make_settings(batch_size: int = 10, cities: tuple[str, ...] = ("Moscow", "Sochi")) -> Settings:
    generator = GeneratorSettings(
        _env_file=None,
        batch_size=batch_size,
        interval_seconds=0.0,
        cities=",".join(cities),
        devices="ios, watch",
        seed=0,
        anomaly_probability=0.0,
        history_start="",
        history_days=0,
        mode="normal",
        burst_duration_seconds=0,
        device_instances=2,
        wait_ready_timeout_seconds=1.0,
    )
    return Settings(generator=generator, clickhouse=ClickHouseSettings(_env_file=None))


def _make_service(
        settings: Settings,
        repo: InMemoryRepository,
        stop_event: threading.Event,
) -> GeneratorService:
    device_catalog = DeviceCatalog(settings.generator.device_list, instances=2)
    city_catalog = CityCatalog(settings.generator.city_list)

    policy = AnomalyPolicy(
        probability=settings.generator.anomaly_probability,
        strength=settings.generator.anomaly_strength,
        rng=random.Random(settings.generator.seed),
    )
    batch_generator = BatchGenerator(
        device_catalog, city_catalog, settings.generator.seed, policy
    )
    retry = RetryPolicy(max_attempts=3, base_delay=0.0, max_delay=0.0)

    return GeneratorService(
        settings=settings,
        batch_generator=batch_generator,
        repository=repo,
        retry=retry,
        stop_event=stop_event,
        clock=lambda: _AT,
        sleep=lambda _: None,
    )


def test_run_once_writes_reference_data_and_one_batch() -> None:
    settings = _make_settings(batch_size=10)
    repo = InMemoryRepository()
    _make_service(settings, repo, threading.Event()).run_once()

    assert len(repo.devices) == 2
    assert len(repo.cities) == 2
    assert len(repo.workouts) == 10


def test_run_with_already_set_stop_writes_no_workouts() -> None:
    settings = _make_settings(batch_size=5)
    repo = InMemoryRepository()
    stop = threading.Event()
    stop.set()

    _make_service(settings, repo, stop).run()

    assert len(repo.devices) == 2
    assert len(repo.cities) == 2
    assert len(repo.workouts) == 0


def test_run_keeps_generating_until_signal() -> None:
    settings = _make_settings(batch_size=5)
    repo = InMemoryRepository()
    stop = threading.Event()
    service = _make_service(settings, repo, stop)

    thread = threading.Thread(target=service.run)
    thread.start()
    time.sleep(0.05)  # даём поработать
    stop.set()
    thread.join(timeout=5)

    assert not thread.is_alive()
    assert len(repo.devices) == 2
    assert len(repo.cities) == 2
    assert len(repo.workouts) >= 5


def test_run_once_propagates_retry_error_when_db_unavailable() -> None:
    settings = _make_settings(batch_size=5)

    class FailingRepository(InMemoryRepository):
        def ensure_schema(self) -> None:
            pass

        def upsert_devices(self, devices) -> None: 
            raise ConnectionError("clickhouse is down")

    repo = FailingRepository()
    with pytest.raises(RetryError):
        _make_service(settings, repo, threading.Event()).run_once()


def test_wait_buffers_until_ready_then_flushes() -> None:
    settings = _make_settings(batch_size=5)
    settings.generator.wait_ready_poll_seconds = 0.0
    settings.generator.wait_ready_timeout_seconds = 5.0
    repo = InMemoryRepository()
    repo.ready = False
    service = _make_service(settings, repo, threading.Event())

    polls = {"n": 0}

    def sleep(_seconds: float) -> None:
        polls["n"] += 1
        if polls["n"] >= 2:
            repo.ready = True

    service._sleep = sleep
    service.run_once()

    assert polls["n"] >= 2
    assert len(repo.workouts) >= 5
    assert service._buffer == []


def test_burst_then_normal_changes_batch_size() -> None:
    settings = _make_settings(batch_size=3)
    settings.generator.mode = "auto"
    settings.generator.burst_duration_seconds = 0.05
    settings.generator.burst_batch_size = 7
    settings.generator.burst_target_rpm = 100_000
    settings.generator.interval_seconds = 0.0
    repo = InMemoryRepository()
    stop = threading.Event()
    service = _make_service(settings, repo, stop)

    thread = threading.Thread(target=service.run)
    thread.start()
    time.sleep(0.15)
    stop.set()
    thread.join(timeout=5)

    assert not thread.is_alive()
    assert len(repo.workouts) >= 7
    assert service._phase_batch_size == 3