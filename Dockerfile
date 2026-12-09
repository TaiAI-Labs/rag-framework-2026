# syntax=docker/dockerfile:1.7
# Ubuntu candidate accepted in isolated V4 and rollback; integrated PR gates required.
# Base digest verified in preflight run 48003424101.
ARG UBUNTU_BASE=ubuntu@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
FROM ${UBUNTU_BASE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app HF_HOME=/app/.cache/huggingface TRANSFORMERS_CACHE=/app/.cache/huggingface
WORKDIR /app
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 python3 passwd \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3 /usr/local/bin/python

FROM base AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential git python3-venv python3-dev \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"
COPY requirements.txt pyproject.toml ./
# Recovery is a declared optional dependency group; include it in the full recovery-capable runtime.
RUN python -c 'import tomllib; from pathlib import Path; p=tomllib.loads(Path("pyproject.toml").read_text()); print(*p["project"]["optional-dependencies"]["recovery"], sep="\n")' > /tmp/recovery-requirements.txt
RUN pip install --upgrade "pip>=26.3" "setuptools>=78.1.1" "wheel>=0.46.2" \
    && pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt -r /tmp/recovery-requirements.txt && pip check && python -m pip uninstall -y pip

FROM base AS runtime
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"
COPY src ./src
COPY examples ./examples
COPY README.md pyproject.toml ./
RUN mkdir -p /app/data /app/logs /app/.cache/huggingface \
    && chown -R appuser:appuser /app/data /app/logs /app/.cache/huggingface
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5).read()"
CMD ["uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
