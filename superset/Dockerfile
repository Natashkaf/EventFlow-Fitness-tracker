FROM apache/superset:latest

USER root

# Драйверы: Postgres (метаданные Superset) + ClickHouse
RUN . /app/.venv/bin/activate && \
    uv pip install \
        "psycopg2-binary>=2.9.9" \
        "clickhouse-connect>=0.8.0"

# SUPERSET_SECRET_KEY задаётся из .env через docker-compose (не хардкодить в образе).
ENV SUPERSET_LOAD_EXAMPLES='no' \
    SUPERSET_CONFIG_PATH=/app/pythonpath/superset_config.py

COPY --chown=superset:superset entrypoint.sh /app/superset-entrypoint.sh
COPY --chown=superset:superset superset_config.py /app/pythonpath/superset_config.py
COPY --chown=superset:superset ensure_db.py /app/ensure_db.py
COPY --chown=superset:superset bootstrap.py /app/bootstrap.py
COPY --chown=superset:superset build_dashboard.py /app/build_dashboard.py
COPY --chown=superset:superset fix_charts.py /app/fix_charts.py
COPY --chown=superset:superset provision_dashboard.py /app/provision_dashboard.py
COPY --chown=superset:superset verify_charts.py /app/verify_charts.py

RUN chmod +x /app/superset-entrypoint.sh

USER superset

EXPOSE 8088
CMD ["/app/superset-entrypoint.sh"]
