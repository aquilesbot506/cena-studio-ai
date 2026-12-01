#!/usr/bin/env bash
set -euo pipefail
disk=/mnt/cena-arquivos
mountpoint -q "$disk"
[[ "$(id -u)" == 1000 ]]
[[ "$(docker network inspect -f '{{.Internal}}' cena-pro-editor-net)" == true ]]
umask 077
work="$(mktemp -d "$disk/cena-pro-worker/agent-test.XXXXXXXX")"
export ANTHROPIC_AUTH_TOKEN="$(cat "$HOME/.config/aiev/omniroute.key")"
test -n "$ANTHROPIC_AUTH_TOKEN"
model=antigravity/claude-sonnet-4-6
docker run --rm --init --network cena-pro-editor-net --user 1000:1000 \
  --cap-drop ALL --security-opt no-new-privileges:true --cpus 2 --memory 4g \
  --pids-limit 512 --shm-size 512m \
  --mount "type=bind,source=$work,target=/work" \
  -e ANTHROPIC_AUTH_TOKEN -e ANTHROPIC_BASE_URL=http://omniroute:20128 \
  -e ANTHROPIC_MODEL="$model" -e ANTHROPIC_DEFAULT_SONNET_MODEL="$model" \
  -e ANTHROPIC_DEFAULT_OPUS_MODEL="$model" -e ANTHROPIC_DEFAULT_HAIKU_MODEL="$model" \
  -e CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  "${CENA_PRO_TEST_IMAGE:-cena-pro-editor:0.7.0-local}" claude -p --model "$model" --permission-mode default \
  --settings '{"sandbox":{"enabled":false}}' \
  --tools 'Bash,Read' --allowedTools 'Bash(ffmpeg *)' Read -- \
  'Leia /home/node/.claude/skills/editor-video/SKILL.md e use FFmpeg para gerar um MP4 vertical 540x960 com 3 segundos e fundo preto, em /work/agent-test.mp4. Não instale nada.'
test -s "$work/agent-test.mp4"
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -show_entries format=duration "$work/agent-test.mp4"
echo "AGENT TEST OK"
