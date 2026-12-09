# --- 1: byg frontend ---
FROM node:24-slim AS web
WORKDIR /web
RUN npm install -g pnpm@12.23.0
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# --- 2: byg Python-miljø og adresseindeks ---
FROM python:3.14-slim AS python-build
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-group pipeline
COPY api/ ./api/
# hele Danmark; data/fyn er kun til tests og lokal udvikling (.dockerignore)
COPY data/dk/ ./data/dk/
# Adresseindekset (SQLite FTS5) bygges én gang her i stedet for ved hver opstart
RUN /app/.venv/bin/python -m api.geocode data/dk/addresses.tsv.gz data/dk/addresses.sqlite
RUN /app/.venv/bin/python -m compileall -q api

# --- 3: runtime (kun Python-miljø, API, data og statisk frontend) ---
FROM python:3.14-slim
WORKDIR /app
COPY --from=python-build /app/.venv ./.venv
COPY --from=python-build /app/api ./api
COPY --from=python-build /app/data/dk ./data/dk
COPY --from=web /web/dist ./web/dist
ENV PYTHONDONTWRITEBYTECODE=1
ENV PORT=8000 DATA_DIR=/app/data/dk STATIC_DIR=/app/web/dist PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health')"
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
