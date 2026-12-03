#!/usr/bin/env bash
# ENTERPRISE 360 V2 container entrypoint.
#
#   entrypoint.sh api    start the FastAPI service on $PORT (default 8000)
#   entrypoint.sh app    start the Streamlit application on $PORT (default 8501)
#   entrypoint.sh build  build the warehouse from raw data, then exit
#   entrypoint.sh test   run the test suite, then exit
#
# The build target is separate on purpose: schema creation should not happen
# inside a web process, and a failed build must fail the job, not a request.
set -euo pipefail

cd /app

case "${1:-api}" in
  api)
    exec uvicorn application.api.main:app \
      --host 0.0.0.0 --port "${PORT:-8000}" \
      --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --log-config /dev/null
    ;;
  app)
    exec streamlit run application/frontend/app.py \
      --server.port "${PORT:-8501}" --server.address 0.0.0.0 \
      --server.headless true --browser.gatherUsageStats false
    ;;
  build)
    python -m src.ingestion.download_data
    python -m src.transformation.load_postgres
    python -m src.transformation.build_marts
    python -m src.analytics.run_sql_library
    ;;
  test)
    python -m unittest discover -s tests -v
    ;;
  *)
    echo "unknown target: $1" >&2
    exit 2
    ;;
esac
