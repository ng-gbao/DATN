# syntax=docker/dockerfile:1
FROM python:3.13.9-slim-bookworm
WORKDIR /app
COPY requirements.txt .
# Optional build CA supports managed development proxies without disabling TLS.
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; \
    pip install --no-cache-dir -r requirements.txt
RUN useradd --uid 10001 --create-home consumer && \
    mkdir -p /state /tokens/consumer /tokens/grafana && \
    chown -R consumer:consumer /state /tokens
COPY server ./server
COPY scripts ./scripts
RUN chmod -R a+rX /app/server /app/scripts
USER consumer
CMD ["python", "-m", "server.consumer"]
