
from __future__ import annotations

from dataclasses import dataclass

from generator.models import City, Device

from .metrics import DeviceProfile


_GENERIC = DeviceProfile(
    mean_duration_seconds=2700,
    duration_amplitude_seconds=600,
    mean_steps=5000,
    steps_amplitude=500,
    mean_heart_rate=140,
    heart_rate_amplitude=10,
)


@dataclass(frozen=True, slots=True)
class _Template:
    name: str
    platform: str
    model: str
    supports_gps: bool
    supports_heart_rate: bool
    profile: DeviceProfile


_IOS = _Template(
    "iPhone",
    "ios",
    "iPhone 15",
    True,
    True,
    DeviceProfile(
        mean_duration_seconds=2700,
        duration_amplitude_seconds=600,
        mean_steps=6000,
        steps_amplitude=400,
        mean_heart_rate=145,
        heart_rate_amplitude=8,
    ),
)
_ANDROID = _Template(
    "Android Phone",
    "android",
    "Pixel 8",
    True,
    True,
    DeviceProfile(
        mean_duration_seconds=2700,
        duration_amplitude_seconds=600,
        mean_steps=6500,
        steps_amplitude=500,
        mean_heart_rate=148,
        heart_rate_amplitude=10,
    ),
)
_WATCH = _Template(
    "Smart Watch",
    "watch",
    "Galaxy Watch 6",
    True,
    True,
    DeviceProfile(
        mean_duration_seconds=2700,
        duration_amplitude_seconds=600,
        mean_steps=7500,
        steps_amplitude=600,
        mean_heart_rate=150,
        heart_rate_amplitude=12,
    ),
)
_WEB = _Template(
    "Web",
    "web",
    "Chrome",
    False,
    False,
    DeviceProfile(
        mean_duration_seconds=2700,
        duration_amplitude_seconds=600,
        mean_steps=0,
        steps_amplitude=0,
        mean_heart_rate=0,
        heart_rate_amplitude=0,
    ),
)

# Ключи = значения GENERATOR_DEVICES (ios, android, web, watch) + человекочитаемые алиасы.
_TEMPLATES: dict[str, _Template] = {
    "ios": _IOS,
    "iphone": _IOS,
    "iphone 15": _IOS,
    "android": _ANDROID,
    "pixel": _ANDROID,
    "watch": _WATCH,
    "galaxy watch": _WATCH,
    "web": _WEB,
    "chrome": _WEB,
}


class DeviceCatalog:
    """Каталог устройств: types × instances → уникальные device_id."""

    def __init__(
        self, devices: list[str], instances: int | None = None
    ) -> None:
        templates = [self._resolve(name) for name in devices]
        if not templates:
            self._devices: list[Device] = []
            self._profiles: dict[int, DeviceProfile] = {}
            return

        count = instances if instances is not None else len(templates)
        count = max(1, count)
        self._devices = []
        self._profiles = {}
        for device_id in range(count):
            tmpl = templates[device_id % len(templates)]
            # Уникальное имя: тип + id, чтобы не путать с «4 типами».
            device = Device(
                device_id=device_id,
                name=f"{tmpl.name}-{device_id}",
                platform=tmpl.platform,
                model=tmpl.model,
                supports_gps=tmpl.supports_gps,
                supports_heart_rate=tmpl.supports_heart_rate,
            )
            self._devices.append(device)
            self._profiles[device_id] = tmpl.profile

    @staticmethod
    def _resolve(device_name: str) -> _Template:
        key = device_name.strip().lower()
        tmpl = _TEMPLATES.get(key)
        if tmpl is not None:
            return tmpl
        # Неизвестный тип: всё равно ставим platform=имя, а не "unknown".
        return _Template(device_name, key or "other", device_name, False, False, _GENERIC)

    def devices(self) -> list[Device]:
        return list(self._devices)

    def profile_for(self, device: Device) -> DeviceProfile:
        return self._profiles[device.device_id]


_CITY_TEMPLATES: dict[str, dict] = {
    "Vladivostok": {
        "region": "Primorsky Krai",
        "country": "Russia",
        "latitude": 43.1155,
        "longitude": 131.8855,
        "population": 600000,
    },
    "Moscow": {
        "region": "Moscow",
        "country": "Russia",
        "latitude": 55.7558,
        "longitude": 37.6173,
        "population": 12500000,
    },
    "Kazan": {
        "region": "Tatarstan",
        "country": "Russia",
        "latitude": 55.7963,
        "longitude": 49.1088,
        "population": 1250000,
    },
    "Sochi": {
        "region": "Krasnodar Krai",
        "country": "Russia",
        "latitude": 43.5855,
        "longitude": 39.7231,
        "population": 450000,
    },
    "Irkutsk": {
        "region": "Irkutsk Oblast",
        "country": "Russia",
        "latitude": 52.2870,
        "longitude": 104.3050,
        "population": 620000,
    },
}

_DEFAULT_CITY = {
    "region": "unknown",
    "country": "unknown",
    "latitude": 0.0,
    "longitude": 0.0,
    "population": 0,
}


class CityCatalog:

    def __init__(self, city_names: list[str]) -> None:
        self._cities = [
            City(
                city_id=index + 1,
                name=name,
                region=_CITY_TEMPLATES.get(name, _DEFAULT_CITY)["region"],
                country=_CITY_TEMPLATES.get(name, _DEFAULT_CITY)["country"],
                latitude=_CITY_TEMPLATES.get(name, _DEFAULT_CITY)["latitude"],
                longitude=_CITY_TEMPLATES.get(name, _DEFAULT_CITY)["longitude"],
                population=_CITY_TEMPLATES.get(name, _DEFAULT_CITY)["population"],
            )
            for index, name in enumerate(city_names)
        ]

    def cities(self) -> list[City]:
        return list(self._cities)
