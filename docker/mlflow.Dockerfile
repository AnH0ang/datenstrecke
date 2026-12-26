FROM ghcr.io/mlflow/mlflow:v3.19.0
RUN pip install --no-cache-dir "psycopg[binary]>=3.3"
RUN useradd --create-home --uid 1000 app && mkdir -p /mlartifacts && chown app:app /mlartifacts
USER app
