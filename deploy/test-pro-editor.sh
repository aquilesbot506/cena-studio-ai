#!/usr/bin/env bash
set -euo pipefail
disk=/mnt/cena-arquivos
mountpoint -q "$disk" || { echo "Disco não montado"; exit 1; }
if [[ "$(id -u)" != 1000 ]]; then
  echo "O runtime usa UID 1000; ajuste o mapeamento antes de continuar."
  exit 1
fi
umask 077
mkdir -p "$disk/cena-pro-worker"
work="$(mktemp -d "$disk/cena-pro-worker/docker-test.XXXXXXXX")"
cat > "$work/index.html" <<'EOF'
<!doctype html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><style>
html,body{margin:0;width:540px;height:960px;background:#101114;color:#ef3038;font:700 54px sans-serif}
#root{display:grid;place-items:center;width:540px;height:960px}
</style></head>
<body><div id="root" data-composition-id="main" data-no-timeline data-start="0" data-duration="2" data-width="540" data-height="960">
<div class="clip" data-start="0" data-duration="2" data-track-index="0">CENA STUDIO PRO</div>
</div></body></html>
EOF
docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges:true \
  --cpus 2 --memory 4g --pids-limit 512 --shm-size 512m \
  --mount "type=bind,source=$work,target=/work" \
  "${CENA_PRO_TEST_IMAGE:-cena-pro-editor:0.7.0-local}" bash -ec '
    claude --version
    ffmpeg -hide_banner -loglevel error -f lavfi -i color=c=black:s=540x960:r=30 -t 2 -threads 2 -c:v libx264 -pix_fmt yuv420p ffmpeg-test.mp4
    ~/.claude/skills/editor-video/.venv/bin/python -c "import cv2,numpy,onnxruntime,ctranslate2,faster_whisper; print(\"IMPORTS OK\")"
    hyperframes render --output hyperframes-test.mp4 --quality draft
    ffprobe -v error -select_streams v:0 -show_entries stream=width,height -show_entries format=duration hyperframes-test.mp4
    test -s ffmpeg-test.mp4 && test -s hyperframes-test.mp4
'
echo "Render de teste salvo em $work"
