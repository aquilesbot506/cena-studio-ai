"""Homologation: re-render a real project's plan with the current engine, outside the app state.

The project folder is mounted read-only at /data/<pid>; results go to /out (a host folder).
Usage (production image, same limits as the Studio):
  docker run --rm --cpus 2 --memory 3g -v ~/cena-studio-ai:/src:ro -v DATA:/data:ro -v OUT:/out -w /tmp cena-studio-ai-studio python /src/tests/compare_render.py <pid> cinematic
"""
import ast
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SRC))
import creative_engine as engine  # noqa: E402
import direction  # noqa: E402
import music as musiclib  # noqa: E402

pid, mode = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "cinematic")
p = Path("/data") / pid
out = Path("/out")
project = json.loads((p / "project.json").read_text(encoding="utf-8"))

# LOOKS straight from app.py (importing app would start the Studio queue)
tree = ast.parse((SRC / "app.py").read_text(encoding="utf-8"))
LOOKS = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
             and getattr(n.targets[0], "id", "") == "LOOKS")

log = []


def run(args, timeout=3600):
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


media = [m for m in project["media_info"] if m.get("kind", "video") == "video"]
base = project["plan"]
plan = {"titulo": base["titulo"], "roteiro": base.get("roteiro", ""),
        "cortes": [{k: c[k] for k in ("arquivo", "inicio", "duracao", "intencao", "texto") if k in c} for c in base["cortes"]]}

t0 = time.time()
track = next((m for m in project["media"] if m["kind"] == "audio"), None)
music_info, reliable = None, False
if track:
    music_info = musiclib.analyze(run, p / "originals" / track["id"])
    reliable = music_info.get("confidence", 0) >= musiclib.MIN_CONFIDENCE
t_music = time.time() - t0

t0 = time.time()
shots = [direction.shot_stats(run, p / "originals" / c["arquivo"], c["inicio"], c["duracao"]) for c in plan["cortes"]]
t_shots = time.time() - t0

W, H = 1080, 1920
engine.treat(plan, mode, media, music_info if reliable else None, shots, (W, H))

work = out / "work"
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
spec = dict(project.get("end_card") or {"name": "CENA", "cta": "Fale com a CENA", "color": "#e53945"})
if spec.get("logo") and not Path(spec["logo"]).is_file():
    spec.pop("logo")
spec["work"] = work
title = work / "title.txt"
title.write_text(engine.wrap(plan["titulo"], W, H, "rise"), encoding="utf-8")
ctx = {"run": run, "change": lambda *a, **k: None, "looks": LOOKS}
proj = {**project, "end_card": spec}

t0 = time.time()
joined, total = engine.render(ctx, p, proj, plan, media, work, W, H, "export", "2", title)
t_render = time.time() - t0

final = out / f"{project['name'].replace(' ', '_')}-v0.6.1-{mode}-1080x1920.mp4"
if track:
    fade = max(0, total - 1.6)
    run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(joined), "-stream_loop", "-1",
         "-i", str(p / "originals" / track["id"]), "-filter_complex_threads", "2", "-filter_complex",
         f"[1:a]atrim=0:{total:.3f},afade=t=out:st={fade:.3f}:d=1.6,volume=0.9[m];[0:a]volume=0.3[a];"
         "[a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[o]",
         "-map", "0:v", "-map", "[o]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", str(final)])
else:
    shutil.copy(joined, final)

info = json.loads(run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                       "stream=nb_read_frames,width,height", "-show_entries", "format=duration", "-of", "json", str(final)]))
man = plan["manifest"]
summary = {
    "project": project["name"], "mode": mode, "cuts": len(plan["cortes"]),
    "music": {k: music_info.get(k) for k in ("bpm", "confidence")} if music_info else None, "music_used": reliable,
    "timing_s": {"music": round(t_music, 1), "shots": round(t_shots, 1), "render": round(t_render, 1)},
    "frames": int(info["streams"][0]["nb_read_frames"]), "manifest_frames": man["frames"],
    "size": f"{info['streams'][0]['width']}x{info['streams'][0]['height']}",
    "duration": float(info["format"]["duration"]),
    "cortes": [{"papel": c.get("papel"), "camera": (shots[i] or {}).get("camera"), "movimento": c.get("movimento"),
                "transicao": c.get("transicao"), "velocidade": c.get("velocidade", 1), "dur": c["duracao"],
                "texto": c.get("texto", "")[:40]} for i, c in enumerate(plan["cortes"])],
    "output": final.name,
}
(out / "render_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
(out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
shutil.rmtree(work, ignore_errors=True)
print(json.dumps(summary, ensure_ascii=False))
