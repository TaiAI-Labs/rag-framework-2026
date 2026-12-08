# Isolated OS/Python runtime preflight. No application or neural dependencies.
ARG TRIXIE_BASE=python:3.11-slim-trixie
ARG UBUNTU_BASE=ubuntu:24.04
FROM ${TRIXIE_BASE} AS trixie
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && python -m venv --without-pip /opt/venv
USER appuser

FROM ${UBUNTU_BASE} AS ubuntu
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 python3 python3-venv passwd \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && python3 -m venv --without-pip /opt/venv
USER appuser
