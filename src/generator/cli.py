from __future__ import annotations

import argparse
import logging
import random
import signal
import threading
from collections.abc import Sequence

from generator.config import ClickHouseSettings, get_settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import CityCatalog, DeviceCatalog
from generator.generation.fitness import BatchGenerator
from generator.repository.base import Repository
from generator.repository.clickhouse import ClickHouseRepository
from generator.repository.in_memory import InMemoryRepository
from generator.service.generator import build_service


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )


def install_signal_handlers(stop_event: threading.Event) -> None:

    def handler(signum: int, frame: object) -> None:
        del signum, frame
        stop_event.set()

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fitness-generator",
        description=(
            "Генератор потока тренировок. Интенсивность: "
            "--mode auto|burst|normal, --batch-size, --burst-*, --target-rpm."
        ),
    )
    parser.add_argument(
        "--repository",
        choices=("in-memory", "clickhouse"),
        default="in-memory",
        help="Куда писать данные (по умолчанию in-memory — для запуска без БД)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Записать один батч и выйти (для быстрой проверки)",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "burst", "normal"),
        default=None,
        help="auto=нагрузка→замедление; burst≈100k/мин; normal≤1 зап/с/станция",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Размер батча в normal-фазе (контраст с --burst-batch-size)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=None,
        dest="interval_seconds",
        help="Базовый интервал между батчами в normal, секунды",
    )
    parser.add_argument(
        "--burst-batch-size",
        type=int,
        default=None,
        help="Размер батча в фазе нагрузки (по умолчанию 5000)",
    )
    parser.add_argument(
        "--target-rpm",
        type=int,
        default=None,
        dest="burst_target_rpm",
        help="Целевая скорость burst, записей/мин (по умолчанию 100000)",
    )
    parser.add_argument(
        "--burst-duration",
        type=float,
        default=None,
        dest="burst_duration_seconds",
        help="Длительность фазы нагрузки, секунды (по умолчанию 60)",
    )
    parser.add_argument(
        "--max-per-station-rps",
        type=float,
        default=None,
        help="Потолок записей/сек на устройство после нагрузки (по умолчанию 1)",
    )
    parser.add_argument(
        "--history-start",
        default=None,
        help="Дата начала backfill YYYY-MM-DD (по умолчанию 2025-01-01)",
    )
    parser.add_argument(
        "--skip-history",
        action="store_true",
        help="Не сидировать историю",
    )
    return parser.parse_args(argv)


def _apply_cli_overrides(settings, args: argparse.Namespace) -> None:
    # перекрывает env - контраст интенсивности задаётся флагами.
    gen = settings.generator
    if args.mode is not None:
        gen.mode = args.mode
    if args.batch_size is not None:
        gen.batch_size = args.batch_size
    if args.interval_seconds is not None:
        gen.interval_seconds = args.interval_seconds
    if args.burst_batch_size is not None:
        gen.burst_batch_size = args.burst_batch_size
    if args.burst_target_rpm is not None:
        gen.burst_target_rpm = args.burst_target_rpm
    if args.burst_duration_seconds is not None:
        gen.burst_duration_seconds = args.burst_duration_seconds
    if args.max_per_station_rps is not None:
        gen.max_per_station_rps = args.max_per_station_rps
    if args.history_start is not None:
        gen.history_start = args.history_start
    if args.skip_history:
        gen.history_start = ""
        gen.history_days = 0


def _make_repository(kind: str, settings: ClickHouseSettings) -> Repository:
    if kind == "clickhouse":
        return ClickHouseRepository(settings)
    return InMemoryRepository()


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = get_settings()
    _apply_cli_overrides(settings, args)
    setup_logging(settings.generator.log_level)

    device_catalog = DeviceCatalog(
        settings.generator.device_list,
        instances=settings.generator.device_instances,
    )
    city_catalog = CityCatalog(settings.generator.city_list)

    anomaly_policy = AnomalyPolicy(
        probability=settings.generator.anomaly_probability,
        strength=settings.generator.anomaly_strength,
        rng=random.Random(settings.generator.seed),
    )
    batch_generator = BatchGenerator(
        device_catalog,
        city_catalog,
        settings.generator.seed,
        anomaly_policy,
        online_probability=settings.generator.online_probability,
    )
    repository = _make_repository(args.repository, settings.clickhouse)

    stop_event = threading.Event()
    install_signal_handlers(stop_event)

    service = build_service(
        settings=settings,
        batch_generator=batch_generator,
        repository=repository,
        stop_event=stop_event,
    )

    if args.once:
        service.run_once()
    else:
        service.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
