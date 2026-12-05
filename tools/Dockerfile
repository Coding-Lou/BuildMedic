# One-off tasks (seed, break, eval, unit tests). Keeps the host free of p4/Python deps.
# Build context is the repository root.
FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ARG P4_BASE_URL
ARG P4_SHA256

ADD --checksum=sha256:${P4_SHA256} --chmod=755 ${P4_BASE_URL}/p4 /usr/local/bin/p4

COPY jenkins/agent/requirements.txt /tmp/agent-requirements.txt
COPY tools/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /repo
