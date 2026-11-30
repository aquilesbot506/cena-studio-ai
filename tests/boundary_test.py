"""Block-boundary test (architect audit of v0.6.1): transitions that cross assembly blocks, content per cut and
audio continuity. Synthetic solid-colour segments with a distinct tone each; BLOCK boundaries at cuts 6/7 and 12/13.

  docker run --rm --cpus 2 --memory 3g -v ~/cena-studio-ai:/src:ro -w /tmp cena-studio-ai-studio python /src/tests/boundary_test.py
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import creative_engine as engine  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="cena-boundary-"))
FAILED = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILED.append(name)


def sh(args):
    return subprocess.run(args, capture_output=True, check=True).stdout


def run(args, timeout=1800):
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


PALETTE = [(220, 30, 30), (30, 200, 40), (40, 60, 220), (230, 210, 30), (200, 40, 200), (30, 200, 210), (240, 240, 240)]
N, W, H = 14, 320, 568
TRANS = {2: "dissolve", 5: "dissolve", 11: "dissolve"}   # 3→4 inside a block; 6→7 and 12→13 across blocks

proj = WORK / "proj"; (proj / "originals").mkdir(parents=True)
media, cuts = [], []
for i in range(N):
    r, g, b = PALETTE[i % len(PALETTE)]
    name = f"c{i:02d}.mp4"
    sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x{r:02x}{g:02x}{b:02x}:s={W}x{H}:r=30:d=3",
        "-f", "lavfi", "-i", f"sine=frequency={220 + 40 * i}:duration=3", "-pix_fmt", "yuv420p", "-c:v", "libx264",
        "-preset", "ultrafast", "-shortest", str(proj / "originals" / name)])
    media.append({"id": name, "duration": 3.0, "fps": 30, "width": W, "height": H, "audio": True})
    tr = TRANS.get(i, "cut")
    cuts.append({"arquivo": name, "inicio": 0.5, "duracao": 1.0, "transicao": tr, "dur_transicao": 0.4 if tr != "cut" else 0,
                 "movimento": "static", "velocidade": 1.0, "texto": ""})
plan = {"titulo": "", "cortes": cuts, "tratamento": {"finish": {}}}
work = proj / "work"; work.mkdir()
ctx = {"run": run, "change": lambda *a, **k: None, "looks": {"Natural": "null"}}
project = {"look": "Natural", "sound_text": {"text_enabled": False}}
joined, total = engine.render(ctx, proj, project, plan, media, work, W, H, "preview", "1", None)
man = plan["manifest"]

raw = sh(["ffmpeg", "-v", "error", "-i", str(joined), "-vf", "scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
frames = [tuple(raw[k:k + 3]) for k in range(0, len(raw), 3)]
check("quadros do arquivo = manifesto", len(frames) == man["frames"], (len(frames), man["frames"]))
check("transições pedidas sobreviveram ao resolve", all(man["cortes"][i]["transicao"] != "cut" for i in TRANS), [c["transicao"] for c in man["cortes"]])


def dist(a, b): return max(abs(x - y) for x, y in zip(a, b))


wrong = []
for c in man["cortes"]:
    mid = c["start_frame"] + c["frames"] // 2
    want = PALETTE[c["index"] % len(PALETTE)]
    if mid < len(frames) and dist(frames[mid], want) > 45: wrong.append((c["index"], frames[mid], want))
check("meio de cada corte mostra o conteúdo certo (sem perda nem duplicação)", not wrong, wrong)

blend_at, clean_at = [], []
for c in man["cortes"][:-1]:
    a, b = PALETTE[c["index"] % len(PALETTE)], PALETTE[(c["index"] + 1) % len(PALETTE)]
    edge = c["start_frame"] + c["frames"]
    win = range(max(0, edge - 14), min(len(frames), edge + 14))
    mixed = [f for f in win if dist(frames[f], a) > 45 and dist(frames[f], b) > 45]
    (blend_at if mixed else clean_at).append(c["index"])
check("mistura de cores exatamente nas transições (inclusive entre blocos)", sorted(blend_at) == sorted(TRANS), (blend_at, sorted(TRANS)))

log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(joined), "-af", "silencedetect=noise=-45dB:d=0.04",
                      "-f", "null", "-"], capture_output=True).stderr.decode(errors="replace")
silences = re.findall(r"silence_start: ([\d.]+)", log)
check("áudio contínuo nas fronteiras (sem silêncio)", not silences, silences)

print()
print("OK" if not FAILED else "FALHAS: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
