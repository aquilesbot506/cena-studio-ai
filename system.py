"""System diagnostics for CENA Studio AI. Read-only; never returns secrets."""
import json
import os
import re
import shutil
import subprocess
import time
from urllib.parse import urlsplit
from flask import Blueprint, jsonify, render_template, request
from version import VERSION

def _cmd(args, timeout=10):
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, check=False)
        return r.returncode == 0, r.stdout.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)

def _read(path):
    try:
        with open(path, encoding="utf-8") as f: return f.read()
    except OSError: return ""

def cpu_info():
    text = _read("/proc/cpuinfo")
    flags = set()
    model = ""
    for line in text.splitlines():
        if line.startswith("flags") and not flags: flags = set(line.split(":", 1)[1].split())
        if line.startswith("model name") and not model: model = line.split(":", 1)[1].strip()
    quota = _read("/sys/fs/cgroup/cpu.max").split()
    limit = None
    if len(quota) == 2 and quota[0] != "max":
        try: limit = round(int(quota[0]) / int(quota[1]), 2)
        except ValueError: pass
    try: load = [round(x, 2) for x in os.getloadavg()]
    except OSError: load = []
    return {"model": model, "cores": os.cpu_count(), "avx": "avx" in flags, "avx2": "avx2" in flags,
            "cgroup_cpu_limit": limit, "load": load}

def memory_info():
    meminfo = {}
    for line in _read("/proc/meminfo").splitlines():
        m = re.match(r"(\w+):\s+(\d+)", line)
        if m: meminfo[m.group(1)] = int(m.group(2)) * 1024
    limit = _read("/sys/fs/cgroup/memory.max").strip()
    used = _read("/sys/fs/cgroup/memory.current").strip()
    return {"host_total": meminfo.get("MemTotal"), "host_available": meminfo.get("MemAvailable"),
            "container_limit": int(limit) if limit.isdigit() else None,
            "container_used": int(used) if used.isdigit() else None}

def register(app, root, tasks, settings_fn, gateway_fn):
    bp = Blueprint("system", __name__)
    started = time.time()

    @bp.get("/system")
    def page():
        return render_template("system.html", csrf=app.config.get("CSRF_TOKEN", ""), version=VERSION)

    @bp.get("/api/system/diagnostics")
    def diagnostics():
        ok_ff, out_ff = _cmd(["ffmpeg", "-hide_banner", "-version"])
        ok_fp, _ = _cmd(["ffprobe", "-version"])
        disk = shutil.disk_usage(root)
        projects = {"total": 0, "by_status": {}}
        for p in root.iterdir():
            f = p / "project.json"
            if not f.is_file(): continue
            try: status = json.loads(f.read_text(encoding="utf-8")).get("status", "?")
            except (OSError, ValueError): status = "invalid"
            projects["total"] += 1
            projects["by_status"][status] = projects["by_status"].get(status, 0) + 1
        beat = {}
        try: beat = json.loads((root / "_studio" / "worker-heartbeat.json").read_text())
        except (OSError, ValueError): pass
        base = os.getenv("AI_BASE_URL", "").strip()
        ai = {"gateway_configured": bool(base), "has_key": bool(os.getenv("AI_API_KEY")),
              "host": (urlsplit(base).hostname or "") if base else "",
              "models": settings_fn(root)}
        if request.args.get("probe") == "1" and base:
            t0 = time.time()
            try:
                data = gateway_fn("/models", timeout=10)
                ai["reachable"] = True
                ai["model_count"] = len(data.get("data", [])) if isinstance(data, dict) else 0
            except Exception as e:
                ai["reachable"] = False; ai["error"] = str(e)[:300]
            ai["latency_ms"] = round((time.time() - t0) * 1000)
        hb_age = round(time.time() - beat["at"]) if beat.get("at") else None
        return jsonify({
            "version": VERSION, "uptime_s": round(time.time() - started),
            "ffmpeg": {"ok": ok_ff and ok_fp, "version": out_ff.splitlines()[0][:120] if out_ff else ""},
            "cpu": cpu_info(), "memory": memory_info(),
            "render": {"threads": os.getenv("RENDER_THREADS", "2"), "queue": tasks.qsize()},
            "disk": {"path": str(root), "total": disk.total, "free": disk.free, "used": disk.used},
            "projects": projects, "ai": ai,
            "motion_worker": {"last_seen_s": hb_age, "online": hb_age is not None and hb_age < 45, "job": beat.get("job")},
        })

    @bp.get("/api/system/status")
    def light_status():
        """Cheap status for the header chips (no subprocesses)."""
        busy = 0
        for f in root.glob("*/project.json"):
            try:
                if json.loads(f.read_text(encoding="utf-8")).get("status") in ("queued", "analyzing", "rendering"): busy += 1
            except (OSError, ValueError): pass
        beat = {}
        try: beat = json.loads((root / "_studio" / "worker-heartbeat.json").read_text())
        except (OSError, ValueError): pass
        return jsonify({"busy": busy, "queue": tasks.qsize(), "worker": bool(beat.get("at")) and time.time() - beat["at"] < 45,
                        "ai": bool(os.getenv("AI_BASE_URL", "").strip())})

    FONT_STYLES = {"regular": "Regular", "medium": "Medium", "semibold": "SemiBold", "bold": "Bold", "black": "Black"}

    @bp.get("/fonts/<weight>")
    def font_file(weight):
        """Inter from the container's own fonts (no third-party font CDN)."""
        from flask import abort, send_file
        if weight not in FONT_STYLES: abort(404)
        try:
            path = subprocess.run(["fc-match", "-f", "%{file}", f"Inter:style={FONT_STYLES[weight]}"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired): abort(404)
        if "nter" not in path or not os.path.isfile(path): abort(404)
        r = send_file(path, mimetype="font/otf" if path.endswith(".otf") else "font/ttf", max_age=86400 * 30)
        r.headers["Cache-Control"] = "public, max-age=2592000"
        return r

    @bp.get("/api/system/cleanup")
    def cleanup_preview():
        import cleanup
        items = cleanup.plan(root)
        by = {}
        for _, size, why in items:
            n, b = by.get(why, (0, 0)); by[why] = (n + 1, b + size)
        return jsonify({"items": len(items), "bytes": sum(x[1] for x in items),
                        "reasons": [{"motivo": k, "itens": v[0], "bytes": v[1]} for k, v in by.items()]})

    @bp.post("/api/system/cleanup")
    def cleanup_run():
        import cleanup
        from gate import try_maintenance
        # Exclusive maintenance reservation: no render can start while files are removed, and the list is
        # recomputed inside the reservation (no check-then-use window).
        ok, res = try_maintenance(root, tasks.qsize, lambda: cleanup.run(root))
        if not ok:
            return jsonify({"error": "Há processamento ativo ou na fila. Tente novamente quando o Studio estiver ocioso."}), 409
        removed, freed = res
        return jsonify({"removed": removed, "bytes": freed})

    app.register_blueprint(bp)
