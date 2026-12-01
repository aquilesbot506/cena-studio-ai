#!/usr/bin/env bash
set -euo pipefail
network=cena-pro-editor-net
if ! docker network inspect "$network" >/dev/null 2>&1; then
  docker network create --internal "$network" >/dev/null
fi
[[ "$(docker network inspect -f '{{.Internal}}' "$network")" == true ]] || { echo "Rede existente não é interna; pare."; exit 1; }
docker inspect omniroute >/dev/null
if ! docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{println $k}}{{end}}' omniroute | grep -Fxq "$network"; then
  docker network connect --alias omniroute "$network" omniroute
fi
echo "Rede interna PRO conectada ao OmniRoute. Nenhuma porta foi publicada."
