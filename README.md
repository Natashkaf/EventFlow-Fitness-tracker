# EventFlow Fitness Tracker

Полная платформа (**ClickHouse + генератор + Superset + Jupyter**) запускается одним
`docker-compose`. Команды ниже используют standalone-бинарник `docker-compose`
(подойдёт и `docker compose`).

Предметная область: **фитнес-трекер** (шаги, пульс, калории, тип активности +
справочники устройств и городов).

## Архитектура

```mermaid
flowchart LR
  G[Generator<br/>Python] -->|HTTP INSERT / ping| CH[(ClickHouse<br/>MergeTree + MV)]
  CH --> S[Apache Superset<br/>BI дашборд]
  CH --> J[Jupyter Notebook<br/>анализ]
  PG[(Postgres)] -.->|метаданные| S
  RD[(Redis)] -.->|кэш| S
```

| Компонент | Роль |
|---|---|
| **generator** | Батчи тренировок, сезонность, аномалии, retry, буфер до готовности CH |
| **ClickHouse** | Факт `workouts` + справочники + AggregatingMergeTree / Materialized View |
| **Superset** | Дашборд, native filters, чарты на сырых данных и на MV |
| **Postgres / Redis** | Метаданные и кэш Superset |
| **Jupyter** | Ноутбук с SQL и графиками matplotlib |

Генератор зависит только от интерфейса `Repository` — хранилище подменяется
(`clickhouse` / `in-memory`) без знания о конкретной СУБД.

## Быстрый старт

```bash
cp .env.example .env   # при необходимости
docker-compose up --build -d
docker-compose ps      # дождаться healthy для clickhouse и superset
```

Остановка:

```bash
docker-compose down
```

Данные ClickHouse и Postgres сохраняются в named volumes и переживают рестарт.

### Порты

| Сервис | URL / порт | Доступ |
|---|---|---|
| **ClickHouse** | `localhost:8123` (HTTP), `9000` (native) | `default` / `clickhouse` |
| **Superset** | http://localhost:8088 | `admin` / `admin` |
| **Дашборд** | http://localhost:8088/superset/dashboard/fitness-dashboard/ | после логина |
| **Jupyter** | http://localhost:8888 | токен `fitness` |

### Docker-образы

| Сервис | Образ |
|---|---|
| clickhouse | `clickhouse/clickhouse-server:latest` |
| postgres | `postgres:16` |
| redis | `redis:7-alpine` |
| generator | сборка из корневого `Dockerfile` |
| superset / bootstrap | сборка из `superset/Dockerfile` |
| jupyter | `jupyter/scipy-notebook:python-3.11` |

URI ClickHouse в Superset:
`clickhousedb://default:clickhouse@clickhouse:8123/fitness`.

## Конфигурация

Шаблон: [`.env.example`](.env.example).

- `GENERATOR_*` — интенсивность, seed, аномалии, retry, history/burst
- `CLICKHOUSE_*` — хост, порт, БД, пользователь
- `SUPERSET_*` — админ, URI ClickHouse в BI

По умолчанию в compose: `GENERATOR_MODE=normal` (без стартового burst).
Для демо нагрузки: `GENERATOR_MODE=auto` или `burst`.

## Генератор

При `docker-compose up` стартует сам:

1. **Буфер** — пока `GET /ping` ≠ 200, батчи копятся в памяти, затем сброс.
2. **Backfill** истории с `2025-01-01` (если ещё нет).
3. При `auto`/`burst`: **Burst** ≈ 100 000 записей/мин, затем **Normal**.
4. При `normal`: сразу тихий поток (≤ 1 запись/с на устройство).

Retry с exponential backoff и graceful shutdown по SIGINT/SIGTERM.

```bash
docker-compose exec generator python -m generator \
  --repository clickhouse --mode burst --skip-history \
  --burst-batch-size 20000 --target-rpm 10000000 --burst-duration 60
```

В логе смотреть `BURST завершён: … ≈N записей/мин` — фактический потолок на машине.

## ClickHouse: схема

- `fitness.workouts` — MergeTree, `PARTITION BY toYYYYMM(timestamp)`
- `fitness.devices`, `fitness.cities` — справочники
- `fitness.workouts_hourly_agg` — AggregatingMergeTree
- `fitness.workouts_hourly_mv` — Materialized View
- `fitness.workouts_hourly_mv_read` — VIEW для BI

Схема создаётся автоматически (`ensure_schema`). Volume: `clickhouse_data`.

## Superset

Автоматически при `compose up` (через `superset-bootstrap`):

- миграции + admin (`superset/entrypoint.sh`)
- коннект к ClickHouse (`ensure_db.py`)
- датасеты и чарты (`provision_dashboard.py`)
- дашборд + native filters + auto-refresh 30 с (`build_dashboard.py`)

На дашборде: Big Number KPI, timeseries, bar, table top-N, фильтры
(период / тип / город), чарты на MV.

### Скриншот дашборда

![Дашборд Superset](docs/screenshots/superset-dashboard.png)

## Jupyter-анализ (финал пайплайна)

Jupyter поднимается отдельным сервисом (`jupyter/scipy-notebook` + `clickhouse-connect`).
Ноутбуки монтируются из `./notebooks`.

```bash
docker-compose up -d jupyter
# открыть http://localhost:8888  (токен входа — fitness)
```

Ноутбук: [`notebooks/fitness_analysis.ipynb`](notebooks/fitness_analysis.ipynb)
(в контейнере — `/home/jovyan/work`).

### Скриншоты Jupyter

![Ноутбук](docs/screenshots/jupyter-notebook.png)

| # | График |
|---|---|
| 1 | ![По часам](docs/screenshots/jupyter-chart-1.png) |
| 2 | ![По типам](docs/screenshots/jupyter-chart-2.png) |
| 3 | ![Доля аномалий](docs/screenshots/jupyter-chart-3.png) |
| 4 | ![Ккал/мин по городам](docs/screenshots/jupyter-chart-4.png) |

