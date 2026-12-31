#!/bin/sh
set -e

# Options de l'add-on (absentes en Docker seul, où LOG_LEVEL est une variable).
if [ -f /data/options.json ]; then
    LOG_LEVEL=$(python3 -c "import json; print(json.load(open('/data/options.json')).get('log_level', 'info'))")
    export LOG_LEVEL
    # Mot de passe de l'accès direct par le port ; vide, seul Ingress est accepté.
    NIDOPARTY_PASSWORD=$(python3 -c "import json; print(json.load(open('/data/options.json')).get('admin_password') or '')")
    export NIDOPARTY_PASSWORD
fi

# Dans le conteneur, adresses et ports sont fixes : ils se changent dans Home Assistant ou dans docker-compose.yml.
export NIDOPARTY_DATA=/data NIDOPARTY_HOST=0.0.0.0 NIDOPARTY_PORT=8099 NIDOPARTY_GUEST_HOST=0.0.0.0 NIDOPARTY_GUEST_PORT=8098

cd /opt/nidoparty
exec python3 -m app.server
