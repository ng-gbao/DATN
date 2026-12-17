FROM python:3.13.9-slim-bookworm
WORKDIR /app
COPY Server/requirements.txt Gateway/requirements.lock /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt "jsonschema==4.26.0" && \
    useradd --uid 10001 --create-home consumer && mkdir /state && chown consumer:consumer /state
COPY Server/server server
COPY Gateway/src/gateway gateway
COPY Gateway/config/common.toml Gateway/config/node_data.schema.json experiments/m10/m10.toml config/
USER consumer
ENTRYPOINT ["python", "-m", "server.raw_consumer"]
