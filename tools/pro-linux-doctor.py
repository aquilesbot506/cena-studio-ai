#!/usr/bin/env python3
"""Non-mutating Linux PRO worker preflight. Native libraries execute in separate processes."""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

home = Path.home()
config = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(home/".claude"))).expanduser()
skill = config/"skills/editor-video"
flags = Path("/proc/cpuinfo").read_text().splitlines() if Path("/proc/cpuinfo").exists() else []
cpu = set(next((s.split(":",1)[1] for s in flags if s.startswith("flags") and ":" in s),"").split())
print("Sistema:", platform.platform())
print("CPU AVX:", "sim" if "avx" in cpu else "não", "| AVX2:", "sim" if "avx2" in cpu else "não")
print("Skill:", "presente" if (skill/"SKILL.md").is_file() else "ausente")
checks = [
    ("Claude Code", ["claude","--version"]),
    ("uv", ["uv","--version"]),
    ("FFmpeg", ["ffmpeg","-version"]),
    ("FFprobe", ["ffprobe","-version"]),
    ("Node", ["node","--version"]),
    ("HyperFrames (CLI existente)", ["hyperframes","--version"]),
]
python = skill/".venv/bin/python"
if python.is_file():
    checks.extend((m, [str(python),"-c",script]) for m,script in [
        ("NumPy", "import numpy as n; print(n.__version__, n.dot([1,2],[3,4]))"),
        ("Pillow", "from PIL import Image; print(Image.new('RGB',(8,8)).size)"),
        ("OpenCV", "import cv2, numpy as n; print(cv2.cvtColor(n.zeros((8,8,3),n.uint8),cv2.COLOR_BGR2GRAY).shape)"),
        ("ONNX Runtime", "import onnxruntime as o; print(o.__version__,o.get_available_providers())"),
        ("CTranslate2", "import ctranslate2 as c; print(c.get_supported_compute_types('cpu'))"),
        ("Faster Whisper", "import faster_whisper; print(faster_whisper.__version__)"),
    ])
else:
    print("Ambiente Python da skill: ausente")
failed = 0
for label, cmd in checks:
    if not shutil.which(cmd[0]):
        print(label+": AUSENTE"); failed += 1; continue
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        line = (proc.stdout or proc.stderr or "").splitlines()
        print(label+":", "OK" if proc.returncode == 0 else "FALHOU (código "+str(proc.returncode)+")", (line[0][:160] if line else ""))
        failed += proc.returncode != 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(label+": FALHOU", type(exc).__name__); failed += 1
print("Verificação de presença/importação apenas; não valida render, modelos, licença ou agente.")
sys.exit(1 if failed or not python.is_file() or not (skill/"SKILL.md").is_file() else 0)
