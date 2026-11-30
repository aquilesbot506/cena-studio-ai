#!/usr/bin/env bash
# Installs the HyperFrames motion worker as a systemd *user* service for the current user.
# Run on the server as the normal user (not root):  bash deploy/install-worker.sh
# The Studio password is typed here, never echoed, and stored only in ~/.config/cena-studio/worker.env (chmod 600).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
CONF="$HOME/.config/cena-studio"
MOTION="$HOME/.local/share/cena-studio-motion"
NODE_BIN="$(ls -d "$HOME"/.nvm/versions/node/v2*/bin 2>/dev/null | sort -V | tail -1 || true)"
[ -z "$NODE_BIN" ] && NODE_BIN="$(dirname "$(command -v node 2>/dev/null || echo /usr/bin/node)")"
CLI="$MOTION/node_modules/.bin/hyperframes"
[ -x "$CLI" ] || { echo "HyperFrames CLI não encontrada em $CLI (veja MOTION.md)"; exit 1; }
[ -x "$NODE_BIN/node" ] || { echo "Node 22+ não encontrado"; exit 1; }
[ -f "$MOTION/node_modules/gsap/dist/gsap.min.js" ] || { echo "GSAP local não encontrado"; exit 1; }
mkdir -p "$CONF" "$HOME/.config/systemd/user"; chmod 700 "$CONF"
# Preferred: exclusive worker credential generated inside the Studio container and written straight to the
# env file (never printed). Falls back to asking for the Studio password.
if (cd "$REPO" && docker compose ps --status running --services 2>/dev/null | grep -qx studio); then
  umask 077
  (cd "$REPO" && docker compose exec -T studio python workertoken.py) | sed 's/^/CENA_STUDIO_WORKER_TOKEN=/' > "$CONF/worker.env.new"
  if grep -q '^CENA_STUDIO_WORKER_TOKEN=.\{20,\}' "$CONF/worker.env.new"; then
    mv "$CONF/worker.env.new" "$CONF/worker.env"; echo "Credencial exclusiva do worker instalada (senha administrativa não é mais usada)."
  else
    rm -f "$CONF/worker.env.new"
  fi
fi
if [ ! -s "$CONF/worker.env" ]; then
  read -rsp "Senha do CENA Studio (não aparece na tela): " PW; echo
  [ ${#PW} -ge 12 ] || { echo "Senha curta demais"; exit 1; }
  # Base64 keeps any character ($, quotes, backslashes, spaces) safe inside a systemd EnvironmentFile.
  umask 077; printf 'CENA_STUDIO_WORKER_PASSWORD_B64=%s\n' "$(printf '%s' "$PW" | base64 -w0)" > "$CONF/worker.env"; unset PW
fi
chmod 600 "$CONF/worker.env"
printf 'PATH=%s:%s:/usr/local/bin:/usr/bin:/bin\nHYPERFRAMES_CLI=%s\n' "$NODE_BIN" "$MOTION/node_modules/.bin" "$CLI" > "$CONF/worker-path.env"
sed "s#%h/cena-studio-ai#$REPO#g" "$REPO/deploy/cena-motion-worker.service" > "$HOME/.config/systemd/user/cena-motion-worker.service"
systemctl --user daemon-reload
systemctl --user enable cena-motion-worker
systemctl --user restart cena-motion-worker
sleep 3; systemctl --user --no-pager status cena-motion-worker | head -12
echo "Logs: journalctl --user -u cena-motion-worker -f"
