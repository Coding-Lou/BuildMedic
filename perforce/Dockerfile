# Perforce P4 Server (p4d), built from the official binaries.
# The APT repository has no arm64 packages, so we download and verify them directly.
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391

ARG P4_BASE_URL
ARG P4_SHA256
ARG P4D_SHA256

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /usr/local/bin/p4  "$P4_BASE_URL/p4" \
 && curl -fsSL -o /usr/local/bin/p4d "$P4_BASE_URL/p4d" \
 && echo "$P4_SHA256  /usr/local/bin/p4"   | sha256sum -c - \
 && echo "$P4D_SHA256  /usr/local/bin/p4d" | sha256sum -c - \
 && chmod 755 /usr/local/bin/p4 /usr/local/bin/p4d

RUN useradd --system --create-home --uid 999 perforce \
 && install -d -o perforce -g perforce /p4/root

COPY --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh

USER perforce
EXPOSE 1666
VOLUME ["/p4/root"]
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
