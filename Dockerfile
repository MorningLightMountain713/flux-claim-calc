# Stage 1: Build frontend
FROM node:22-alpine AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit
COPY frontend/ ./
# Shown in the page footer
ARG APP_VERSION=dev
ENV VITE_APP_VERSION=$APP_VERSION
RUN npm run build

# Stage 2: Install Python dependencies and build
FROM astral/uv:python3.13-alpine AS python-build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
RUN uv sync --frozen --no-dev --no-editable --compile-bytecode

# Stage 3: Minimal runtime
FROM python:3.13-alpine
WORKDIR /app

# Copy the venv from the build stage (same /app path so shebangs match)
COPY --from=python-build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Copy frontend static files
COPY --from=frontend-build /build/dist /app/static

EXPOSE 8000

CMD ["flux-claim-calc"]
