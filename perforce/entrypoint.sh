#!/usr/bin/env bash
# First start: initialize the server and create the superuser. Later starts: just run p4d.
# Depots, workspaces and other users are deliberately NOT created here.
set -euo pipefail

: "${P4ADMIN_USER:?set P4ADMIN_USER in .env}"
: "${P4ADMIN_PASSWORD:?set P4ADMIN_PASSWORD in .env}"

ROOT=/p4/root
MARKER="$ROOT/.bootstrapped"
LOCAL=localhost:1666

if [[ ! -f "$MARKER" ]]; then
    echo "[bootstrap] initializing a new server in $ROOT"
    # Listen on localhost only, so nobody else can claim superuser during setup.
    p4d -r "$ROOT" -p "$LOCAL" -J journal -L log -d
    for _ in $(seq 1 30); do
        p4 -p "$LOCAL" info -s >/dev/null 2>&1 && break
        sleep 1
    done

    admin() { p4 -p "$LOCAL" -u "$P4ADMIN_USER" "$@"; }

    # On a security=4 server, setting a password is what creates the first user.
    printf '%s\n%s\n' "$P4ADMIN_PASSWORD" "$P4ADMIN_PASSWORD" | admin passwd >/dev/null
    printf '%s\n' "$P4ADMIN_PASSWORD" | admin login >/dev/null
    admin user -o | sed 's/^Email:.*/Email: admin@localhost/' | admin user -i
    admin protect -o | admin protect -i
    admin protects -m
    admin logout >/dev/null
    admin login <<<"$P4ADMIN_PASSWORD" >/dev/null
    admin admin stop
    rm -f "${P4TICKETS:-$HOME/.p4tickets}"

    touch "$MARKER"
    echo "[bootstrap] done"
fi

exec p4d -r "$ROOT" -p 0.0.0.0:1666 -J journal -L log
