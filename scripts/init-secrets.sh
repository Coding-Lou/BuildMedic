#!/usr/bin/env bash
# Generates .env and the SSH keys. Safe to re-run: existing files are kept.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p secrets eval/results

for name in agent_ssh_key agent_1_host_key agent_2_host_key; do
    [[ -f "secrets/$name" ]] || ssh-keygen -q -t ed25519 -N '' -C '' -f "secrets/$name"
done

if [[ -f .env ]]; then
    echo ".env already exists, left unchanged"
    exit 0
fi

random_password() { echo "Bm-$(openssl rand -hex 12)"; }
cat > .env <<ENV
JENKINS_ADMIN_ID=admin
JENKINS_ADMIN_PASSWORD=$(random_password)
P4ADMIN_USER=admin
P4ADMIN_PASSWORD=$(random_password)
P4_JENKINS_PASSWORD=$(random_password)
P4_DEV_PASSWORD=$(random_password)
GRAFANA_ADMIN_PASSWORD=$(random_password)
AGENT_SSH_PUBKEY="$(cat secrets/agent_ssh_key.pub)"
ANTHROPIC_API_KEY=
TRIAGE_MODEL=claude-opus-5-5
ENV
echo "Created .env"
