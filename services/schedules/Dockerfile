# Schedules service image for AWS Lambda with the Lambda Web Adapter (004 plan: AWS resources).
# Build from the repository root: docker build -f services/schedules/Dockerfile -t getaudits-schedules .
# The Lambda Web Adapter comes from this organization's copy in GitHub Packages
# (.github/workflows/base-images.yml); local builds pass the public source instead.
ARG ADAPTER_IMAGE=ghcr.io/getaudits/aws-lambda-adapter:0.9.1
FROM ${ADAPTER_IMAGE} AS adapter

FROM ghcr.io/astral-sh/uv:0.14 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services/shared ./services/shared
COPY services/schedules ./services/schedules
RUN uv sync --frozen --no-dev --no-editable --package getaudits-schedules

FROM python:3.12-slim
COPY --from=adapter /lambda-adapter /opt/extensions/lambda-adapter
ENV AWS_LWA_PORT=8080 AWS_LWA_READINESS_CHECK_PATH=/api/schedules/health \
    PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY services/schedules/migrations /app/migrations
EXPOSE 8080
CMD ["uvicorn", "getaudits_schedules.main:app", "--host", "0.0.0.0", "--port", "8080"]
