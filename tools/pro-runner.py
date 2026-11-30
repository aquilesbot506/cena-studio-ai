#!/usr/bin/env python3
"""Run the installed, licensed editor in an isolated project directory (interactive Claude Code)."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--work-root", type=Path, default=Path.home() / "CENA-PRO-projects")
    ap.add_argument("--headless", action="store_true", help="Executa Claude Code em modo print, com as permissões normais do runtime. Não contorna bloqueios.")
    args = ap.parse_args()
    skill = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home()/".claude"))).expanduser() / "skills/editor-video/SKILL.md"
    if not skill.is_file():
        ap.error("Instale o EDIT IA PRO licenciado neste computador primeiro.")
    claude = shutil.which("claude")
    if not claude:
        ap.error("Claude Code CLI não encontrado. Instale e autentique antes.")
    for command in ("ffmpeg", "ffprobe", "node"):
        if not shutil.which(command):
            ap.error("Dependência ausente no PATH: " + command)
    args.work_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="cena-pro-", dir=args.work_root))
    with zipfile.ZipFile(args.bundle) as z:
        names = set()
        for entry in z.infolist():
            rel = PurePosixPath(entry.filename)
            if entry.filename in names or entry.is_dir() or not (entry.filename in {"BRIEFING.md", "projeto-cena.json"} or
                    (len(rel.parts) == 2 and rel.parts[0] == "originals" and rel.parts[1] not in {".", ".."} and
                    "\\" not in rel.parts[1] and ":" not in rel.parts[1])):
                raise ValueError("Entrada inesperada no pacote: " + entry.filename)
            names.add(entry.filename)
            dest = work.joinpath(*rel.parts)
            if work.resolve() not in dest.resolve().parents:
                raise ValueError("Caminho inválido")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, dest.open("xb") as out:
                shutil.copyfileobj(source, out)
    if not {"BRIEFING.md", "projeto-cena.json"}.issubset(names):
        raise ValueError("Briefing ausente")
    json.loads((work/"projeto-cena.json").read_text(encoding="utf-8"))
    print("Projeto:", work, flush=True)
    print("Revise os pedidos de permissão do Claude. Nenhum modo de bypass é ativado.", flush=True)
    prompt = ("Use a skill editor-video instalada. Leia BRIEFING.md e projeto-cena.json, "
              "analise originals/, faça uma amostra e siga a direção CENA. "
              "Preserve originais e mantenha os arquivos deste trabalho nesta pasta. "
              "Peça aprovação antes da versão final. Informe o caminho de cada MP4.")
    if args.headless:
        prompt += (" Modo não interativo: produza uma amostra, revise tecnicamente, depois gere um candidato final; "
                   "não publique nada. Grave somente o candidato final revisado como CENA-FINAL.mp4 na raiz deste projeto. Se uma permissão for negada, informe a limitação e encerre.")
        return subprocess.call([claude, "--print", "--permission-mode", "default", prompt], cwd=work)
    return subprocess.call([claude, "--permission-mode", "default", prompt], cwd=work)

if __name__ == "__main__":
    raise SystemExit(main())
