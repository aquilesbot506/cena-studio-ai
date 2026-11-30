"""Benchmark P0-01/P0-02: block assembly at 1080x1920 with 30 and 60 cuts.

Run inside the production image with the container limits, e.g.:
  docker run --rm --cpus 2 --memory 3g -v ~/cena-studio-ai:/src:ro -w /tmp cena-studio-ai-studio python /src/tests/bench_blocks.py 30
(one container per size, so memory.peak belongs to that run)

Reports, per run: wall time, cgroup memory.peak (whole container), number of FFmpeg passes,
max inputs per pass, frames rendered vs manifest. Uses synthetic sources only.
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import creative_engine as engine  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="bench-"))
CALLS = []


def sh(args):
    return subprocess.run(args, capture_output=True, check=True).stdout


def run(args, timeout=3600):
    CALLS.append(args)
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


def cg(name):
    for base in ("/sys/fs/cgroup",):
        p = Path(base) / name
        if p.is_file():
            try:
                return int(p.read_text().split()[0])
            except ValueError:
                return None
    return None


def reset_peak():
    p = Path("/sys/fs/cgroup/memory.peak")
    try:
        p.write_text("0")  # supported on newer kernels; ignored otherwise
        return True
    except OSError:
        return False


def clip(name, seconds, fps, size="1920x1080"):
    path = WORK / name
    sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:d={seconds}:r={fps}",
        "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-shortest", str(path)])
    return path


LOOKS = {"Natural": "eq=contrast=1.02", "Cinematic Contrast": "eq=contrast=1.1"}
SRC_SPEC = [(30, "1920x1080"), (60, "1920x1080"), (30, "1080x1920"), (30, "3840x2160")]
srcs = [clip(f"src{k}.mp4", 20, fps, size) for k, (fps, size) in enumerate(SRC_SPEC)]

results = []
for n in [int(a) for a in sys.argv[1:]] or [30, 60]:
    proj = WORK / f"proj{n}"
    (proj / "originals").mkdir(parents=True)
    media = []
    for k, pth in enumerate(srcs):
        dst = proj / "originals" / pth.name
        dst.write_bytes(pth.read_bytes())
        w, h = map(int, SRC_SPEC[k][1].split("x"))
        media.append({"id": pth.name, "duration": 20.0, "fps": SRC_SPEC[k][0], "width": w, "height": h, "audio": True})
    plan = {"titulo": f"Benchmark {n} cortes",
            "cortes": [{"arquivo": media[i % len(media)]["id"], "inicio": round(0.7 * (i % 20), 2), "duracao": 1.0}
                       for i in range(n)]}
    engine.treat(plan, "social", media, None, None, (1080, 1920))
    work = proj / "work"
    work.mkdir()
    (work / "title.txt").write_text(plan["titulo"], encoding="utf-8")
    project = {"look": "Cinematic Contrast", "sound_text": {"text_enabled": True, "color": "#e53945"},
               "end_card": {"name": "CENA", "cta": "Fale com a CENA", "color": "#e53945", "work": work}}
    plan["cortes"][2]["texto"] = "Estrutura completa de palco e LED"
    ctx = {"run": run, "change": lambda *a, **k: None, "looks": LOOKS}
    CALLS.clear()
    reset_ok = reset_peak()
    base = cg("memory.current")
    samples = []
    stop = threading.Event()

    def sampler():
        while not stop.is_set():
            v = cg("memory.current")
            if v:
                samples.append(v)
            stop.wait(0.2)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()
    t0 = time.time()
    joined, total = engine.render(ctx, proj, project, plan, media, work, 1080, 1920, "export", "2", work / "title.txt")
    wall = time.time() - t0
    stop.set()
    th.join()
    peak = max(samples) if samples else None
    peak_kernel = cg("memory.peak")
    info = json.loads(sh(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_frames", "-of", "json", str(joined)]))
    frames = int(info["streams"][0]["nb_read_frames"])
    passes = [sum(1 for a in c if a == "-i") for c in CALLS if c[0] == "ffmpeg" and "-filter_complex_script" in c]
    tr = {}
    for c in plan["manifest"]["cortes"]:
        tr[c.get("transicao", "cut")] = tr.get(c.get("transicao", "cut"), 0) + 1
    inter = sum(f.stat().st_size for f in work.rglob("*") if f.is_file())
    r = {"cuts": n, "wall_s": round(wall, 1), "cgroup_peak_mb": round(peak / 2**20) if peak else None,
         "cgroup_peak_kernel_mb": round(peak_kernel / 2**20) if peak_kernel else None, "peak_reset": reset_ok, "base_mb": round(base / 2**20) if base else None,
         "ffmpeg_calls": sum(1 for c in CALLS if c[0] == "ffmpeg"), "assembly_passes": len(passes),
         "max_inputs_per_pass": max(passes) if passes else 0, "frames": frames,
         "manifest_frames": plan["manifest"]["frames"], "frames_match": frames == plan["manifest"]["frames"],
         "transitions": tr, "work_mb": round(inter / 2**20)}
    results.append(r)
    print(json.dumps(r, ensure_ascii=False), flush=True)
    for f in work.rglob("seg-*"):
        f.unlink()

print("RESULT", json.dumps(results, ensure_ascii=False))
