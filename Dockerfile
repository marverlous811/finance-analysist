FROM ghcr.io/astral-sh/uv:0.14.0 AS uv
FROM python:3.12-slim-bookworm AS runtime

COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /opt/worker
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project \
    && groupadd --gid 10001 worker \
    && useradd --uid 10001 --gid 10001 --no-create-home worker \
    && install -d -m 0700 -o worker -g worker /data

COPY src/document_worker ./src/document_worker
ENV PATH="/opt/worker/.venv/bin:$PATH" PYTHONPATH="/opt/worker/src" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["python", "-m", "document_worker"]
