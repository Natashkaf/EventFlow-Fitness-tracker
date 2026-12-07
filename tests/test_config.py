from datetime import date

from generator.config import ClickHouseSettings, GeneratorSettings


def test_generator_defaults() -> None:
    settings = GeneratorSettings(_env_file=None)
    assert settings.batch_size == 100
    assert settings.interval_seconds == 1.0
    assert settings.seed == 42
    assert settings.anomaly_probability == 0.02
    assert settings.anomaly_strength == 3.0
    assert settings.retry_max_attempts == 5
    assert settings.retry_base_delay_seconds == 0.5
    assert settings.retry_backoff_factor == 2.0
    assert settings.history_start_date == date(2025, 1, 1)
    assert settings.mode == "auto"
    assert settings.burst_target_rpm == 100_000
    assert settings.max_per_station_rps == 1.0
    assert "Vladivostok" in settings.city_list
    assert "ios" in settings.device_list


def test_burst_interval_matches_target_rpm() -> None:
    settings = GeneratorSettings(
        _env_file=None, burst_batch_size=5000, burst_target_rpm=100_000
    )
    assert settings.burst_interval_seconds() == 3.0


def test_normal_interval_respects_per_station_cap() -> None:
    settings = GeneratorSettings(
        _env_file=None,
        batch_size=100,
        interval_seconds=0.01,
        device_instances=100,
        max_per_station_rps=1.0,
    )
    # cap_rps = 100 → min_interval = 1.0
    assert settings.normal_interval_seconds() == 1.0


def test_clickhouse_defaults() -> None:
    settings = ClickHouseSettings(_env_file=None)
    assert settings.host == "localhost"
    assert settings.port == 8123
    assert settings.database == "fitness"
    assert settings.user == "default"


def test_env_overrides_with_prefixes(monkeypatch) -> None:
    monkeypatch.setenv("GENERATOR_BATCH_SIZE", "25")
    monkeypatch.setenv("GENERATOR_INTERVAL_SECONDS", "0.5")
    monkeypatch.setenv("GENERATOR_CITIES", "Moscow, Sochi")
    monkeypatch.setenv("GENERATOR_DEVICES", "ios, watch")
    monkeypatch.setenv("CLICKHOUSE_HOST", "ch.internal")

    generator = GeneratorSettings(_env_file=None)
    clickhouse = ClickHouseSettings(_env_file=None)

    assert generator.batch_size == 25
    assert generator.interval_seconds == 0.5
    assert generator.city_list == ["Moscow", "Sochi"]
    assert generator.device_list == ["ios", "watch"]
    assert clickhouse.host == "ch.internal"


def test_city_list_parses_comma_string() -> None:
    settings = GeneratorSettings(cities="A,B, C", _env_file=None)
    assert settings.city_list == ["A", "B", "C"]


def test_device_list_parses_comma_string() -> None:
    settings = GeneratorSettings(devices="ios, android, web", _env_file=None)
    assert settings.device_list == ["ios", "android", "web"]