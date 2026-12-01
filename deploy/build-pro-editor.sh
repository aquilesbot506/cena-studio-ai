#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
skill="$HOME/cena-pro-lab/skills/editor-video"
disk=/mnt/cena-arquivos
mountpoint -q "$disk" || { echo "Disco de projetos não montado"; exit 1; }
for f in SKILL.md pyproject.toml uv.lock LICENSE.md; do
  test -f "$skill/$f" || { echo "Arquivo privado ausente: $f"; exit 1; }
done
for s in hyperframes-cli media-use; do
  test -f "$HOME/.claude/skills/$s/SKILL.md" || { echo "Skill ausente: $s"; exit 1; }
done
umask 077
ctx="$(mktemp -d "$disk/.cena-pro-build.XXXXXXXX")"
trap 'rm -rf -- "$ctx"' EXIT
for s in editor-video hyperframes-cli media-use; do
  src="$HOME/.claude/skills/$s"
  if [[ "$s" == editor-video ]]; then src="$skill"; fi
  mkdir "$ctx/$s"
  rsync -a --safe-links --exclude='.venv' --exclude='.env*' --exclude='node_modules' --exclude='__pycache__' --exclude='.git' "$src/" "$ctx/$s/"
done
cp "$repo/deploy/pro-editor.Dockerfile" "$ctx/Dockerfile"
docker build -t cena-pro-editor:0.7.0-local "$ctx"
echo "Imagem privada criada localmente. Não publique nem envie a imagem ao registry."
