#!/usr/bin/env bash
# Creates depots, users, permissions and typemap, then submits the library and the
# sample game. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

export P4TICKETS=/tmp/seed-tickets
admin() { p4 -u "$P4ADMIN_USER" "$@"; }

echo "$P4ADMIN_PASSWORD" | admin login >/dev/null

for depot in game build; do
    if ! admin depots | grep -q "^Depot $depot "; then
        admin depot -o "$depot" | admin depot -i
    fi
done

ensure_user() {
    local name="$1" full_name="$2" password="$3"
    if ! admin users | grep -q "^$name "; then
        printf 'User: %s\nEmail: %s@localhost\nFullName: %s\n' "$name" "$name" "$full_name" |
            admin user -f -i
    fi
    # A password set by the superuser is marked "expired" until the account changes it
    # itself, so set a throwaway one first and then change it as that user.
    local temporary
    temporary="Tmp-$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    printf '%s\n%s\n' "$temporary" "$temporary" | admin passwd "$name" >/dev/null
    printf '%s\n%s\n%s\n' "$temporary" "$password" "$password" |
        P4TICKETS=/tmp/seed-tickets p4 -u "$name" passwd >/dev/null
}
ensure_user jenkins "Jenkins automation" "$P4_JENKINS_PASSWORD"
ensure_user dev "Game developer" "$P4_DEV_PASSWORD"

# Jenkins needs a ticket that does not expire in the middle of the night.
printf 'Group: automation\nTimeout: unlimited\nPasswordTimeout: unlimited\nUsers:\n\tjenkins\n' |
    admin group -i

# Least privilege. "open" lets Jenkins manage workspaces but not submit.
# Only the superuser can write //build: the library there runs trusted in Jenkins.
admin protect -i <<PROTECT
Protections:
	super user $P4ADMIN_USER * //...
	write user dev * //game/...
	read user dev * //build/...
	open user jenkins * //game/...
	read user jenkins * //build/...
PROTECT

# Unmergeable binary assets are exclusive-open by default.
admin typemap -i <<'TYPEMAP'
TypeMap:
	binary+l //....fbx
	binary+l //....psd
	binary+l //....uasset
TYPEMAP

python tools/bm.py publish
echo "Seed complete."
