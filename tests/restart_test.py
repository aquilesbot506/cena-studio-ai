#!/usr/bin/env python3
"""Crash-recovery test: the Studio is killed (SIGKILL) mid-render and restarted on the same data.
The persistent queue must resume the task and the project must finish. Offline, synthetic media.
Usage: python3 tests/restart_test.py
"""
import base64
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="cena-restart-"))
PASSWORD = "restart-test-password-123"
AUTH = "Basic " + base64.b64encode(f"admin:{PASSWORD}".encode()).decode()
FAILED = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILED.append(name)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


def start(port):
    code = ("import sys;sys.path.insert(0,%r);import app;from werkzeug.serving import make_server;"
            "make_server('127.0.0.1',%d,app.app,threaded=True).serve_forever()") % (str(REPO), port)
    env = {**os.environ, "DATA_DIR": str(DATA), "STUDIO_PASSWORD": PASSWORD, "AI_BASE_URL": "", "RENDER_THREADS": "1"}
    proc = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1); return proc
        except Exception: time.sleep(0.1)
    raise RuntimeError("Studio não iniciou")


def call(port, path, data=None, csrf=None, ctype=None):
    h = {"Authorization": AUTH}
    if csrf: h["X-Studio-CSRF"] = csrf
    if ctype: h["Content-Type"] = ctype
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=h,
                                                       method="POST" if data is not None else "GET"), timeout=60) as r:
        return r.status, r.read()


def csrf_of(port):
    html = call(port, "/")[1].decode()
    return html.split('name="csrf" content="')[1].split('"')[0]


media = Path(tempfile.mkdtemp(prefix="cena-restart-media-"))
clip = media / "longo.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=40",
                "-f", "lavfi", "-i", "sine=f=220:d=40", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", str(clip)], check=True)

port = free_port()
proc = start(port)
token = csrf_of(port)
boundary = "----cena"
fields = {"name": "Reinício", "style": "Institucional premium", "look": "Natural", "format": "16:9", "duration": "40", "prompt": ""}
body = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode() for k, v in fields.items())
body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"videos\"; filename=\"longo.mp4\"\r\n"
         "Content-Type: video/mp4\r\n\r\n").encode() + clip.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
pid = json.loads(call(port, "/api/projects", body, token, f"multipart/form-data; boundary={boundary}")[1])["id"]
call(port, f"/api/projects/{pid}/plan", b"", token)
for _ in range(100):
    if json.loads((DATA / pid / "project.json").read_text())["status"] == "planned": break
    time.sleep(0.2)
call(port, f"/api/projects/{pid}/export", b"", token)

# Kill hard while FFmpeg is rendering segments.
for _ in range(300):
    st = json.loads((DATA / pid / "project.json").read_text())
    if st["status"] == "rendering" and st["progress"] >= 25: break
    time.sleep(0.1)
check("render em andamento antes da queda", st["status"] == "rendering", st["status"])
proc.send_signal(signal.SIGKILL); proc.wait()
def orphans():
    n = set()
    for _cmd in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            parts = _cmd.read_bytes().split(b"\0")
            if Path(parts[0].decode()).name == "ffmpeg" and str(DATA).encode() in b" ".join(parts): n.add(int(_cmd.parent.name))
        except (OSError, ValueError, IndexError): pass
    return n
old_orphans = orphans()
check("existem FFmpeg órfãos do Studio morto (cenário real)", len(old_orphans) > 0, old_orphans)

port2 = free_port()
proc2 = start(port2)
def _alive(pid_):
    try:
        st_ = Path(f"/proc/{pid_}/stat").read_text().split(")")[-1].split()[0]
        return st_ != "Z"
    except OSError: return False
check("o próprio Studio encerra os órfãos ao iniciar", not any(_alive(x) for x in old_orphans), [x for x in old_orphans if _alive(x)])
st = json.loads((DATA / pid / "project.json").read_text())
check("após reinício o projeto volta para a fila", st["status"] in ("queued", "analyzing", "rendering"), (st["status"], st.get("warning"), st.get("error")))
for _ in range(1200):
    st = json.loads((DATA / pid / "project.json").read_text())
    if st["status"] in ("ready", "error"): break
    time.sleep(0.2)
check("tarefa retomada e concluída", st["status"] == "ready" and (DATA / pid / "export.mp4").is_file(), (st["status"], st.get("error")))
out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(DATA / pid / "export.mp4")],
                     capture_output=True, text=True).stdout.strip()
check("exportação íntegra após retomada", out and abs(float(out) - 40) < 1, out)
proc2.terminate(); proc2.wait()

# --- Crash between "finalizing" in project.json and the queue insert (P0-02): reconciliation re-queues it.
sys.path.insert(0, str(REPO))
pj = DATA / pid / "project.json"
obj = json.loads(pj.read_text())
jid = "a" * 32
mdir = DATA / pid / "motion" / jid; mdir.mkdir(parents=True)
os.link(DATA / pid / "export.mp4", mdir / "base.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mdir / "base.mp4"), "-t", "4", "-c:v", "libx264", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(mdir / "motion.mp4")], check=True)
obj["motion_job"] = {"id": jid, "status": "finalizing", "source": "export", "width": 1920, "height": 1080, "duration": 4.0,
                     "full_duration": 40.0, "created": time.time(), "title": "x", "style": "minimal"}
pj.write_text(json.dumps(obj))
# --- A01: a second project-less scenario is not possible here, so chain it: after the finalization below,
#     an opening left in "preparing" without its queue task must be re-queued and become claimable.

from taskqueue import TaskQueue
obj2_id = pid  # same project: the auto task runs after the finalization (queue order)
port3 = free_port()
proc3 = start(port3)
for _ in range(1500):
    o = json.loads(pj.read_text())
    if o["motion_job"]["status"] not in ("finalizing",) and o["status"] not in ("queued", "rendering", "analyzing"): break
    time.sleep(0.2)
check("finalização órfã reenfileirada e publicada após reinício", o["motion_job"]["status"] == "ready"
      and (o.get("deliverable") or {}).get("export", {}).get("job") == jid, (o["motion_job"].get("status"), o.get("deliverable")))
proc3.terminate(); proc3.wait()
o = json.loads(pj.read_text())
jid2 = "b" * 32
mdir2 = DATA / pid / "motion" / jid2; mdir2.mkdir(parents=True)
os.link(DATA / pid / "export.mp4", mdir2 / "base.mp4")
(mdir2 / "index.html").write_text("<html></html>")
o["motion_job"] = {"id": jid2, "status": "preparing", "source": "export", "width": 1920, "height": 1080, "duration": 4.0,
                   "full_duration": 40.0, "created": time.time(), "title": "y", "style": "minimal"}
pj.write_text(json.dumps(o))
port35 = free_port()
proc35 = start(port35)
for _ in range(600):
    o = json.loads(pj.read_text())
    if o["motion_job"]["status"] != "preparing": break
    time.sleep(0.2)
check("abertura em 'preparing' sem tarefa é reenfileirada e fica disponível (A01)", o["motion_job"]["status"] == "queued"
      and (mdir2 / "footage.mp4").is_file(), o["motion_job"]["status"])
proc35.terminate(); proc35.wait()
o["motion_job"]["status"] = "cancelled"; pj.write_text(json.dumps(o))
TaskQueue(DATA / "_studio" / "queue.db").put((DATA / pid, "auto"))
o = json.loads(pj.read_text()); o["status"] = "queued"; o["auto_request"] = {"mode": "cinematic", "render": "preview"}; pj.write_text(json.dumps(o))
port4 = free_port()
proc4 = start(port4)
for _ in range(1500):
    o = json.loads(pj.read_text())
    if (o.get("auto_run") or {}).get("status") in ("done", "rejected", "partial", "error", "cancelled") and o["status"] not in ("queued", "rendering", "analyzing"): break
    time.sleep(0.2)
check("tarefa automática enfileirada sobrevive ao reinício e conclui (contexto pronto antes do worker)",
      (o.get("auto_run") or {}).get("status") == "done", ((o.get("auto_run") or {}).get("status"), o["status"], o.get("error")))
proc4.terminate(); proc4.wait()
print()
print("OK" if not FAILED else "FALHAS: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
