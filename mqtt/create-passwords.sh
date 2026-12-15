#!/usr/bin/env bash
# create-passwords.sh: build mqtt/passwd (the broker's account file) from .env.
#
# The passwords stay in .env; Mosquitto only receives their hashes (PBKDF2-SHA512),
# so reading mqtt/passwd does not reveal them. mosquitto_passwd runs INSIDE the
# eclipse-mosquitto image: nothing has to be installed on this machine.
#
# Usage (from anywhere):   bash mqtt/create-passwords.sh
# Run it before the first `docker compose up`, and again after changing a password.

set -euo pipefail  # stop at the first error, on unset variables, and on failed pipes

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo_root"

if [[ ! -f .env ]]; then
    echo "ERREUR : .env introuvable (copiez .env.example)." >&2
    exit 1
fi
set -a; . ./.env; set +a  # export every key of .env to this script

for name in MQTT_SIMULATOR_USER MQTT_SIMULATOR_PASSWORD MQTT_BACKEND_USER MQTT_BACKEND_PASSWORD; do
    if [[ -z "${!name:-}" ]]; then  # ${!name} reads the variable whose name is in $name
        echo "ERREUR : $name manque dans .env." >&2
        exit 1
    fi
done

# The ACL grants rights by user name: a name in .env that is not in mqtt/acl
# would log in but be allowed nothing, which is hard to debug. Refuse it now.
for user in "$MQTT_SIMULATOR_USER" "$MQTT_BACKEND_USER"; do
    if ! grep -qx "user $user" mqtt/acl; then
        echo "ERREUR : l'utilisateur '$user' n'apparaît pas dans mqtt/acl." >&2
        exit 1
    fi
done

if [[ -d mqtt/passwd ]]; then
    # Happens when `docker compose up` ran before this script: Docker created a folder.
    echo "ERREUR : mqtt/passwd est un dossier. Supprimez-le (rmdir mqtt/passwd) puis relancez." >&2
    exit 1
fi

# -e NAME passes the value from this shell's environment, so the passwords never
# appear on a command line (visible to other users through `ps`).
# The file is written in place (-c truncates it), keeping the same inode, so a
# running broker that has it mounted sees the new content.
docker run --rm \
    -e MQTT_SIMULATOR_USER -e MQTT_SIMULATOR_PASSWORD \
    -e MQTT_BACKEND_USER -e MQTT_BACKEND_PASSWORD \
    -v "$repo_root/mqtt:/work" \
    eclipse-mosquitto:2.0 \
    sh -c '
        # mosquitto_passwd expects to edit a root-owned file; the broker then reads
        # it as the "mosquitto" user. Hand it to root while editing, then back.
        if [ -f /work/passwd ]; then chown root:root /work/passwd; fi &&
        mosquitto_passwd -c -b /work/passwd "$MQTT_SIMULATOR_USER" "$MQTT_SIMULATOR_PASSWORD" &&
        mosquitto_passwd -b /work/passwd "$MQTT_BACKEND_USER" "$MQTT_BACKEND_PASSWORD" &&
        chown mosquitto:mosquitto /work/passwd &&
        chmod 600 /work/passwd
    '
echo "mqtt/passwd écrit (2 comptes, mots de passe hachés)."

# A running broker reads the file again on SIGHUP, without disconnecting anyone.
if docker compose ps --status running --services 2>/dev/null | grep -qx mosquitto; then
    docker compose kill -s HUP mosquitto >/dev/null
    echo "Broker en marche : comptes rechargés."
fi
