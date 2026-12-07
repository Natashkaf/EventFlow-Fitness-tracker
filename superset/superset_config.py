from __future__ import annotations

import os

from flask_caching.backends.rediscache import RedisCache

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

SQLALCHEMY_DATABASE_URI = os.environ.get(
    "SQLALCHEMY_DATABASE_URI",
    "postgresql+psycopg2://superset:superset@postgres:5432/superset",
)

REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
REDIS_USER = os.environ.get("REDIS_USER", "")
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD", "")


def _redis_cache(db: int, key_prefix: str) -> dict:
    cfg = {
        "CACHE_TYPE": "RedisCache",
        "CACHE_DEFAULT_TIMEOUT": 300,
        "CACHE_KEY_PREFIX": key_prefix,
        "CACHE_REDIS_HOST": REDIS_HOST,
        "CACHE_REDIS_PORT": REDIS_PORT,
        "CACHE_REDIS_DB": db,
    }
    if REDIS_PASSWORD:
        cfg["CACHE_REDIS_PASSWORD"] = REDIS_PASSWORD
    if REDIS_USER:
        cfg["CACHE_REDIS_USERNAME"] = REDIS_USER
    return cfg


CACHE_CONFIG = _redis_cache(1, "superset_cache_")
DATA_CACHE_CONFIG = _redis_cache(2, "superset_data_")
FILTER_STATE_CACHE_CONFIG = _redis_cache(3, "superset_filter_")
EXPLORE_FORM_DATA_CACHE_CONFIG = _redis_cache(4, "superset_explore_")

RESULTS_BACKEND = RedisCache(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD or None,
    key_prefix="superset_results_",
    db=5,
)

SQLLAB_CTAS_NO_LIMIT = True
WTF_CSRF_ENABLED = True
TALISMAN_ENABLED = False
