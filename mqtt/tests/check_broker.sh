#!/usr/bin/env bash
# check_broker.sh: proves the MQTT broker accepts what it should and REFUSES the rest.
#
# Uses the mosquitto_sub / mosquitto_pub clients that ship inside the container,
# so nothing has to be installed on this machine. The broker must be running:
#     docker compose up -d mosquitto
#     bash mqtt/tests/check_broker.sh
# Prints PASS or FAIL per case; exits with 1 if any case fails.

set -uo pipefail  # no -e: a refused connection is an expected result here

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$repo_root"
set -a; . ./.env; set +a

# Example topics of Démo 1 (ids: company 1, zone 1, station 2, equipment 3, sensor 5, actuator 3).
DATA_TOPIC="ns4e/1/1/2/3/5/data"
ACK_TOPIC="ns4e/1/1/2/3/3/ack"
CMD_TOPIC="ns4e/1/1/2/3/3/cmd"
ALL_DATA="ns4e/+/+/+/+/+/data"
ALL_ACK="ns4e/+/+/+/+/+/ack"
ALL_CMD="ns4e/+/+/+/+/+/cmd"

failures=0

report() {  # report <label> <ok: 0|1>
    if [[ "$2" == 0 ]]; then echo "PASS  $1"; else echo "FAIL  $1"; failures=$((failures + 1)); fi
}

# Runs a shell command inside the broker container. Credentials are passed with
# `-e NAME` (value taken from this script's environment), never on a command line.
in_broker() {
    SIM_USER="$MQTT_SIMULATOR_USER" SIM_PW="$MQTT_SIMULATOR_PASSWORD" \
    BACK_USER="$MQTT_BACKEND_USER" BACK_PW="$MQTT_BACKEND_PASSWORD" \
    docker compose exec -T -e SIM_USER -e SIM_PW -e BACK_USER -e BACK_PW mosquitto sh -c "$1"
}

# delivery <label> <subscriber: SIM|BACK> <sub topic> <publisher: SIM|BACK> <pub topic> <expected: yes|no>
# Starts a subscriber, publishes one unique message, and checks whether it arrived.
delivery() {
    local label="$1" sub="$2" sub_topic="$3" pub="$4" pub_topic="$5" expected="$6"
    local message="check-$RANDOM-$RANDOM"
    local received
    received="$(in_broker "
        mosquitto_sub -h localhost -u \"\$${sub}_USER\" -P \"\$${sub}_PW\" -t '$sub_topic' -C 1 -W 3 &
        sleep 0.7  # let the subscription reach the broker before publishing
        mosquitto_pub -h localhost -u \"\$${pub}_USER\" -P \"\$${pub}_PW\" -t '$pub_topic' -m '$message' -q 1
        wait
    " 2>/dev/null)"
    if [[ "$expected" == yes ]]; then
        [[ "$received" == "$message" ]]; report "$label" $?
    else
        [[ "$received" != *"$message"* ]]; report "$label" $?
    fi
}

# refused_connection <label> <credentials as mosquitto_sub options>
refused_connection() {
    local output
    output="$(in_broker "mosquitto_sub -h localhost $2 -t '$DATA_TOPIC' -C 1 -W 2" 2>&1)"
    [[ "$output" == *"not authorised"* ]]; report "$1" $?
}

if ! docker compose ps --status running --services 2>/dev/null | grep -qx mosquitto; then
    echo "ERREUR : le broker ne tourne pas (docker compose up -d mosquitto)." >&2
    exit 1
fi

# --- Logging in -----------------------------------------------------------------
refused_connection "connexion anonyme refusée" ""
refused_connection "mauvais mot de passe refusé" "-u \"\$SIM_USER\" -P mauvais-mot-de-passe"

# --- The normal flows of Démo 1 -------------------------------------------------
delivery "simulateur -> mesure -> backend"        BACK "$ALL_DATA" SIM  "$DATA_TOPIC" yes
delivery "simulateur -> accusé -> backend"        BACK "$ALL_ACK"  SIM  "$ACK_TOPIC"  yes
delivery "backend -> commande -> simulateur"      SIM  "$ALL_CMD"  BACK "$CMD_TOPIC"  yes

# --- What the ACL must block ----------------------------------------------------
delivery "le simulateur ne peut pas envoyer de commande"  SIM  "$ALL_CMD"  SIM  "$CMD_TOPIC"  no
delivery "le backend ne peut pas inventer une mesure"     BACK "$ALL_DATA" BACK "$DATA_TOPIC" no

# Mosquitto 2.0 ACCEPTS a wide subscription like ns4e/#, then filters each message
# against the ACL at delivery. So the real check is: a wide subscription must not
# reveal what the account may not read. The simulator has no right to read measurements.
delivery "abonnement ns4e/# : le simulateur ne lit pas les mesures" SIM "ns4e/#" SIM "$DATA_TOPIC" no

echo
if (( failures > 0 )); then
    echo "$failures cas en échec."
    exit 1
fi
echo "Tous les cas passent."
