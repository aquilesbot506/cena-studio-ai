#!/usr/bin/env bash
# Consolidated upgrade for the existing CENA installation. No deletion of media or private runtime.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
[[ "$(id -un)" == cena && "$(id -u)" == 1000 ]] || { echo "Execute como cena, não como root."; exit 1; }
mountpoint -q /mnt/cena-arquivos || { echo "Disco de projetos não montado."; exit 1; }
test -s "$HOME/.config/cena-studio/pro-worker.token"
test -s "$HOME/.config/aiev/omniroute.key"
docker image inspect cena-pro-editor:0.7.0-local >/dev/null
docker compose config -q
sudo -v
# Do not interrupt existing jobs. User should not submit new work during the update.
idle() {
  [[ -z "$(docker ps -q --filter name=cena-pro-job-)" ]] || return 1
  docker compose exec -T studio python - <<'PY'
import json, time, os
from pathlib import Path
root=Path(os.environ.get("DATA_DIR","/data"))
for f in root.glob("*/project.json"):
    obj=json.loads(f.read_text())
    if obj.get("status") in ("queued","analyzing","rendering") or (obj.get("motion_job") or {}).get("status") in ("preparing","queued","running","cancelling","finalizing"):
        raise SystemExit(3)
for f in root.glob("*/pro-job.json"):
    job=json.loads(f.read_text())
    if job.get("status")=="queued" or (job.get("status")=="running" and job.get("lease_until",0)>time.time()):
        raise SystemExit(3)
PY
}
echo "Verificando se as filas estão livres. Não envie novos vídeos durante a atualização."
deadline=$((SECONDS+7500))
until idle; do
  (( SECONDS < deadline )) || { echo "Ainda há edição ativa; nada foi reiniciado."; exit 1; }
  echo "Aguardando a tarefa atual terminar..."
  sleep 30
done
echo "Compilando e testando o novo runtime privado..."
python3 -m py_compile tools/pro-worker.py tools/pro-runner.py
umask 077
ctx="$(mktemp -d /mnt/cena-arquivos/.cena-pro-upgrade.XXXXXXXX)"
trap 'rm -rf -- "$ctx"' EXIT
cp deploy/pro-runtime-0.7.1.Dockerfile "$ctx/Dockerfile"
docker build --pull=false -t cena-pro-editor:0.7.1-local "$ctx"
bash deploy/connect-pro-network.sh
CENA_PRO_TEST_IMAGE=cena-pro-editor:0.7.1-local bash deploy/test-pro-editor.sh
CENA_PRO_TEST_IMAGE=cena-pro-editor:0.7.1-local bash deploy/test-pro-agent.sh
echo "Validando nova aplicação, preservando o container em uso..."
cid="$(docker compose ps -q studio)"
test -n "$cid"
old_image="$(docker inspect -f '{{.Image}}' "$cid")"
image_tag="$(docker inspect -f '{{.Config.Image}}' "$cid")"
backup_tag="cena-studio-ai-rollback:$(date +%Y%m%d-%H%M%S)"
docker image tag "$old_image" "$backup_tag"
docker compose build studio
docker compose run --rm --no-deps -T --entrypoint python studio -c 'from pathlib import Path; [compile(p.read_text(),str(p),"exec") for p in (Path("/app/pro_editor.py"),Path("/app/gate.py"),Path("/app/pro_worker_token.py"))]'
docker compose run --rm --no-deps -T --entrypoint python studio - < tests/pro_test.py
idle || { echo "Uma nova tarefa apareceu. Aguarde o término antes de atualizar."; exit 1; }
# Preserve project metadata (not large original media); no DB or media migration is necessary.
mkdir -p /mnt/cena-arquivos/cena-studio-ai/backups
backup="/mnt/cena-arquivos/cena-studio-ai/backups/pro-metadata-$(date +%Y%m%d-%H%M%S).tar.gz"
docker compose exec -T studio python - <<'PY' > "$backup"
import os, sys, tarfile
from pathlib import Path
root=Path(os.environ.get("DATA_DIR","/data"))
with tarfile.open(fileobj=sys.stdout.buffer,mode="w|gz") as tar:
    for pattern in ("*/project.json","*/pro-job.json"):
        for f in root.glob(pattern):
            if f.is_file(): tar.add(f,arcname=str(f.relative_to(root)))
PY
sudo systemctl stop cena-pro-worker.service
if [[ -n "$(docker ps -q --filter name=cena-pro-job-)" ]]; then
  echo "Container de edição ainda ativo. Não recrie o Studio; confira o job."
  exit 1
fi
echo "Instalando dashboard OLED e worker..."
if ! docker compose up -d --no-build studio; then
  docker image tag "$backup_tag" "$image_tag"
  docker compose up -d --no-build studio || true
  echo "Falha de implantação. Dashboard anterior restaurado se possível; worker parado para diagnóstico."
  exit 1
fi
ready=0
for i in $(seq 1 40); do
  if curl -fsS --max-time 3 http://127.0.0.1:13100/health | grep -q '0.7.1-pro-beta'; then ready=1; break; fi
  sleep 3
done
if [[ "$ready" != 1 ]]; then
  docker image tag "$backup_tag" "$image_tag"
  docker compose up -d --no-build studio || true
  echo "Health check falhou. Dashboard anterior restaurado se possível; worker parado para diagnóstico."
  exit 1
fi
sudo install -m 0644 deploy/cena-pro-worker.system.service /etc/systemd/system/cena-pro-worker.service
sudo systemctl daemon-reload
sudo systemctl enable --now cena-pro-worker.service
sleep 5
sudo systemctl is-active --quiet cena-pro-worker.service
docker compose ps
curl -fsS http://127.0.0.1:13100/health
echo
echo "CENA PRO 0.7.1: DEPLOY OK"
echo "Acesse https://cena-server.tail6aa395.ts.net:8463/"
echo "Backup metadata: $backup"
echo "Imagem anterior preservada: $backup_tag"
echo "Teste uma edição real. Aprovação artística continua sendo humana."
