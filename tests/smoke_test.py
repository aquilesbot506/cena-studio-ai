#!/usr/bin/env python3
"""End-to-end smoke test for CENA Studio AI.

Runs entirely offline: synthetic videos are generated with FFmpeg (lavfi) and a
fake OpenAI-compatible gateway stands in for OmniRoute. No real media, no
credentials and no network access are required.

Usage (from the repository root):
    python3 tests/smoke_test.py
Exit code 0 means every check passed.
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="cena-smoke-"))
PASSWORD = "smoke-test-password-123"

# ---------------------------------------------------------------- fake gateway
CALLS = []

class FakeGateway(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, obj, code=200):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/v1/models":
            return self._json({"data": [{"id": "fake-director"}, {"id": "fake-vision"}]})
        self._json({}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        CALLS.append(body)
        msgs = body["messages"]
        last = msgs[-1]["content"]
        if isinstance(last, list) and "duas metades" in last[0]["text"]:
            img = base64.b64decode(last[1]["image_url"]["url"].split(",", 1)[1])
            rgb = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-vf", "crop=64:64:32:96,scale=1:1", "-f", "rawvideo",
                                  "-pix_fmt", "rgb24", "pipe:1"], input=img, capture_output=True).stdout
            rgb2 = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-vf", "crop=64:64:160:96,scale=1:1", "-f", "rawvideo",
                                   "-pix_fmt", "rgb24", "pipe:1"], input=img, capture_output=True).stdout
            names = {"vermelho": (255, 0, 0), "azul": (0, 0, 255), "verde": (0, 128, 0), "amarelo": (255, 255, 0),
                     "branco": (255, 255, 255), "preto": (0, 0, 0)}
            near = lambda c: min(names, key=lambda n: sum((a - b) ** 2 for a, b in zip(names[n], c)))
            content = {"esquerda": near(rgb[:3]), "direita": near(rgb2[:3])}
        elif isinstance(last, list):  # vision batch
            ids = [c["text"].split()[1] for c in last if c["type"] == "text" and c["text"].startswith("Quadro ")]
            content = {"quadros": [{"id": i, "descricao": "Palco com estrutura de LED", "nota": 8,
                                    "enquadramento": "aberto", "luz": "contraste alto", "uso": "abertura"} for i in ids]
                                  + [{"id": ids[0], "descricao": "duplicado", "nota": 1}, {"id": "F99", "descricao": "inexistente", "nota": 9}]}
        elif "status" in last and "ok" in last and len(msgs) == 1:
            content = {"status": "ok"}
        else:
            payload = json.loads(last)
            media = payload.get("midia", [])
            if "agentes" in msgs[0]["content"] or payload.get("agente"):
                content = {"resposta": "ok"}
            else:
                content = {"titulo": "Teste IA", "roteiro": "Abertura, meio e fim.",
                           "cortes": [{"arquivo": m["id"], "inicio": 0.5, "duracao": 2.0,
                                       "intencao": "mostrar estrutura", "texto": "CENA"} for m in media]}
        self._json({"choices": [{"message": {"content": json.dumps(content)}}]})

server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGateway)
threading.Thread(target=server.serve_forever, daemon=True).start()

os.environ.update(DATA_DIR=str(DATA), STUDIO_PASSWORD=PASSWORD, RENDER_THREADS="2",
                  AI_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1",
                  AI_MODEL="fake-director", AI_API_KEY="")
sys.path.insert(0, str(REPO))
import app as studio  # noqa: E402

client = studio.app.test_client()
AUTH = {"Authorization": "Basic " + base64.b64encode(f"admin:{PASSWORD}".encode()).decode()}
HDR = {**AUTH, "X-Studio-CSRF": studio.TOKEN}
FAILED = []

def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILED.append(name)

def synth(path, seconds, color, audio=True, size="640x360"):
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
            f"testsrc2=size={size}:rate=30:duration={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    args += ["-vf", f"drawbox=x=0:y=0:w=iw:h=20:color={color}:t=fill", "-c:v", "libx264",
             "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if audio: args += ["-c:a", "aac", "-shortest"]
    subprocess.run(args + [str(path)], check=True)

def wait(pid, timeout=240):
    start = time.time()
    while time.time() - start < timeout:
        obj = client.get(f"/api/creative/{pid}", headers=AUTH).get_json()
        if obj["status"] not in ("queued", "analyzing", "rendering"):
            import gate as _g  # the FFmpeg worker releases the render slot just after the status changes
            for _ in range(100):
                if _g.state()["owner"] is None and studio.TASKS.qsize() == 0: break
                time.sleep(0.05)
            return obj
        time.sleep(0.5)
    raise TimeoutError(pid)

def motion_ready(pid, timeout=120):
    """Manual openings are prepared by the FFmpeg queue before they can be claimed."""
    for _ in range(int(timeout / 0.2)):
        st = client.get(f"/api/creative/{pid}", headers=AUTH).get_json().get("motion_job", {}).get("status")
        if st != "preparing": break
        time.sleep(0.2)
    import gate as _g
    for _ in range(100):
        if _g.state()["owner"] is None and studio.TASKS.qsize() == 0: break
        time.sleep(0.05)
    return st

def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_name",
                          "-of", "json", str(path)], capture_output=True, check=True)
    return json.loads(out.stdout)

# ---------------------------------------------------------------------- tests
work = Path(tempfile.mkdtemp(prefix="cena-media-"))
clips = [work / "a.mp4", work / "b.mov", work / "c-silent.mp4"]
synth(clips[0], 6, "red"); synth(clips[1], 5, "blue"); synth(clips[2], 4, "green", audio=False)

# Every page renders and its inline JavaScript parses (catches broken <script> blocks).
import re as _re, shutil as _sh
_node = _sh.which("node")
for url in ["/", "/studio", "/creative", "/sound", "/intelligence", "/system"]:
    page = client.get(url, headers={"Authorization": "Basic " + base64.b64encode(f"admin:{PASSWORD}".encode()).decode()})
    html_ = page.get_data(as_text=True)
    ok = page.status_code == 200 and html_.count("<script") == html_.count("</script>")
    if ok and _node:
        for body in _re.findall(r"<script[^>]*>(.*?)</script>", html_, _re.S):
            tf = Path(tempfile.mktemp(suffix=".js")); tf.write_text(body)
            ok = ok and subprocess.run([_node, "--check", str(tf)], capture_output=True).returncode == 0
            tf.unlink()
    print(("PASS " if ok else "FAIL ") + f"página {url} e scripts")
    if not ok: FAILED.append("página " + url)

r = client.get("/health")
FONT_OK = client.get("/static/cena.css", headers=AUTH).status_code == 200
check("design system servido", FONT_OK)
check("health público", r.status_code == 200 and r.get_json()["status"] == "ok")
check("auth obrigatória", client.get("/api/projects").status_code == 401)
check("CSRF obrigatório", client.post("/api/projects", headers=AUTH).status_code == 403)

def create(name, use_ai=False, fmt="9:16", duration=8):
    files = {"name": name, "style": "High Energy", "look": "Dark Premium", "format": fmt,
             "duration": str(duration), "prompt": "Valorizar estrutura de LED", "overlay": "on",
             "videos": [(c.open("rb"), c.name) for c in clips]}
    if use_ai: files["use_ai"] = "on"
    r = client.post("/api/projects", headers=HDR, data=files, content_type="multipart/form-data")
    for _, (f, _n) in enumerate(files["videos"]): f.close()
    return r

r = create("Local")
check("criar projeto", r.status_code == 201, r.data[:200])
pid = r.get_json()["id"]

check("preview sem plano bloqueado", client.post(f"/api/projects/{pid}/preview", headers=HDR).status_code == 400)
client.post(f"/api/projects/{pid}/plan", headers=HDR)
obj = wait(pid)
check("plano local", obj["status"] == "planned" and obj["plan_source"] == "local", obj.get("error"))
check("duração do plano", abs(obj["plan"]["duracao"] - 8) < 0.05, obj["plan"]["duracao"])

client.post(f"/api/projects/{pid}/storyboard", headers=HDR)
obj = wait(pid)
check("storyboard", obj["status"] == "planned" and obj["storyboard"] and all(x["frame"] for x in obj["storyboard"]), obj.get("error"))

client.post(f"/api/projects/{pid}/preview", headers=HDR)
obj = wait(pid)
check("prévia", obj["status"] == "preview_ready", obj.get("error"))
info = probe(DATA / pid / "preview.mp4")
v = [s for s in info["streams"] if s["codec_name"] == "h264"][0]
check("prévia 540x960", (v["width"], v["height"]) == (540, 960), v)

client.post(f"/api/projects/{pid}/export", headers=HDR)
obj = wait(pid)
check("exportação", obj["status"] == "ready", obj.get("error"))
info = probe(DATA / pid / "export.mp4")
v = [s for s in info["streams"] if s["codec_name"] == "h264"][0]
check("export 1080x1920", (v["width"], v["height"]) == (1080, 1920), v)
check("export com áudio", any(s["codec_name"] == "aac" for s in info["streams"]))
check("export duração", abs(float(info["format"]["duration"]) - 8) < 0.6, info["format"]["duration"])
check("download export", client.get(f"/api/projects/{pid}/media/export", headers=AUTH).status_code == 200)
check("handoff ZIP", client.get(f"/api/creative/{pid}/handoff", headers=AUTH).status_code == 200)

# AI via fake OmniRoute
r = create("IA", use_ai=True, fmt="16:9")
pid2 = r.get_json()["id"]
client.post(f"/api/projects/{pid2}/plan", headers=HDR)
obj = wait(pid2)
check("plano IA (metadados)", obj["plan_source"] == "IA", obj.get("warning") or obj.get("error"))

r = client.post(f"/api/projects/{pid2}/vision", headers=HDR, json={"consent": False})
check("visão exige consentimento", r.status_code == 400)
client.post(f"/api/intelligence/settings", headers=HDR, json={"director": "fake-director", "vision": "fake-vision"})
client.post(f"/api/projects/{pid2}/vision", headers=HDR, json={"consent": True})
obj = wait(pid2)
check("plano IA visual", obj["plan_source"] == "IA visual", obj.get("warning") or obj.get("error"))
check("relatório visual", obj["vision_report"]["observed"] > 0)
check("teste de conexão", client.post("/api/intelligence/test", headers=HDR, json={"role": "vision"}).get_json()["ok"])
r = client.post("/api/intelligence/test-vision", headers=HDR)
check("teste Vision com imagem real", r.status_code == 200 and r.get_json()["ok"], r.data[:200])
check("lista de modelos", "fake-vision" in client.get("/api/intelligence/models", headers=AUTH).get_json()["models"])

# Diagnostics (v0.4.1+)
r = client.get("/api/system/diagnostics", headers=AUTH)
if r.status_code != 404:
    d = r.get_json()
    check("diagnóstico", r.status_code == 200 and d["ffmpeg"]["ok"] and "disk" in d, d)
    check("diagnóstico sem segredos", PASSWORD not in r.get_data(as_text=True))

# Automatic Creative Editing (v0.5.0+)
r = client.get("/api/auto/modes", headers=AUTH)
if r.status_code != 404:
    modes = r.get_json()
    check("modos de produção", {"cinematic", "commercial", "social"} <= set(modes["modes"]))
    # Licensed-style kit with transition SFX (synthetic WAV) for the Sound agent.
    import io, zipfile
    wav = work / "whoosh.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.4:a=0.2", str(wav)], check=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.write(wav, "pack/assets/sfx/whoosh-01.wav")
    buf.seek(0)
    r = client.post("/api/studio/kits", headers=HDR, data={"kit": (buf, "sfx.zip")}, content_type="multipart/form-data")
    check("kit SFX importado", r.status_code == 201, r.data[:200])
    r = client.post("/api/studio/brands", headers=HDR, data={"name": "CENA", "accent": "#ff2233", "subtitle": "Produções"},
                    content_type="multipart/form-data")
    brand = r.get_json()["id"]
    r = create("Auto", fmt="9:16", duration=10)
    pid3 = r.get_json()["id"]
    r = client.post(f"/api/auto/{pid3}", headers=HDR,
                    json={"mode": "social", "consent_vision": True, "consent_text_ai": True, "brand": brand, "render": "preview"})
    check("auto iniciado", r.status_code == 202, r.data[:300])
    obj = wait(pid3, 400)
    run_ = obj.get("auto_run", {})
    check("auto concluído", obj["status"] == "preview_ready" and run_.get("status") == "awaiting_motion",
          json.dumps(run_, ensure_ascii=False)[:600] + " " + str(obj.get("error")))
    steps = {s["agent"]: s["status"] for s in run_.get("steps", [])}
    check("auto etapas registradas", steps and all(v in ("done", "skipped", "fallback") for v in steps.values()), steps)
    check("auto prévia existe", (DATA / pid3 / "preview.mp4").is_file())
    check("auto grava relatório visual revisável", (obj.get("vision_report") or {}).get("observed", 0) > 0)
    vr = obj["vision_report"]["frames"]
    check("Vision descarta IDs duplicados/inexistentes", len(vr) == len({f["id"] for f in vr}) and all(f["descricao"] != "duplicado" for f in vr), len(vr))
    check("abertura única com HyperFrames", obj["overlay"] is False)
    t0, clear = 0.0, True
    for c in obj["plan"]["cortes"]:
        if t0 < 4.0 and c.get("texto"): clear = False
        t0 += c["duracao"]
    check("sem texto de cena durante a abertura HyperFrames", clear)
    check("auto duração completada", abs(obj["plan"]["duracao"] - 10) < 0.3, obj["plan"]["duracao"])
    check("auto SFX aplicados", steps.get("sound") == "done" and obj["sound_text"]["effects"], steps)
    check("auto cor da marca", obj["sound_text"]["color"] == "#ff2233")
    check("auto abertura HyperFrames na fila", obj.get("motion_job", {}).get("status") == "queued", obj.get("motion_job"))
    # Render gate: the motion worker gets a job only when the render slot is free.
    import gate, threading as _th
    gate._state["ffmpeg_waiting"] = True
    check("gate recusa claim com FFmpeg aguardando", client.post("/api/studio/claim", headers=HDR).status_code == 204)
    gate._state["ffmpeg_waiting"] = False
    gate._state["owner"] = "ffmpeg"
    check("gate recusa claim com FFmpeg renderizando", client.post("/api/studio/claim", headers=HDR).status_code == 204)
    gate.release_ffmpeg()
    r = client.post("/api/studio/jobs", headers=HDR, json={"project": pid, "source": "export", "title": "Segundo job"})
    check("base com título básico é re-renderizada sem título antes da abertura", r.status_code == 202 and r.get_json().get("status") == "waiting_base", r.data[:200])
    obj = wait(pid, 400)
    check("abertura enfileirada automaticamente após a nova base", obj["overlay"] is False and obj.get("export_overlay") is False
          and obj.get("motion_job", {}).get("status") == "queued" and not obj.get("pending_motion"), (obj.get("export_overlay"), obj.get("motion_job", {}).get("status")))
    results = []
    def _claim():
        results.append(studio.app.test_client().post("/api/studio/claim", headers=HDR).status_code)
    ts = [_th.Thread(target=_claim) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    check("dois jobs, quatro workers simultâneos: só um renderiza", sorted(results) == [200, 204, 204, 204], results)
    running = [x for x in (pid, pid3) if client.get(f"/api/creative/{x}", headers=AUTH).get_json()["motion_job"]["status"] == "running"]
    check("apenas um job em execução", len(running) == 1, running)
    # Finish whichever was claimed first if it is not pid3, so the following checks use pid3's job.
    if running[0] != pid3:
        j = client.get(f"/api/creative/{pid}", headers=AUTH).get_json()["motion_job"]
        client.post(f"/api/studio/jobs/{pid}/{j['id']}/error", headers={**HDR, "X-Lease-Token": j["lease_token"]}, json={"error": "fim do teste"})
        check("job seguinte liberado após o primeiro terminar", client.post("/api/studio/claim", headers=HDR).status_code == 200)
    obj = client.get(f"/api/creative/{pid3}", headers=AUTH).get_json()
    job = obj["motion_job"]
    check("segundo claim recusado com motion em execução", client.post("/api/studio/claim", headers=HDR).status_code == 204)
    LT = {**HDR, "X-Lease-Token": job["lease_token"]}
    r = client.post(f"/api/studio/jobs/{pid3}/{job['id']}/heartbeat", headers=HDR)
    check("heartbeat sem token de reserva recusado", r.status_code == 409, r.status_code)
    r = client.post(f"/api/studio/jobs/{pid3}/{job['id']}/heartbeat", headers={**HDR, "X-Lease-Token": "0" * 32})
    check("heartbeat com token errado recusado", r.status_code == 409, r.status_code)
    r = client.post(f"/api/studio/jobs/{pid3}/{job['id']}/heartbeat", headers=LT)
    check("heartbeat do worker durante render", r.status_code == 204)
    # Motion result without audio is rejected.
    noaudio = work / "noaudio.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={job['width']}x{job['height']}:rate=30:duration={job['duration']}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(noaudio)], check=True)
    r = client.post(f"/api/studio/jobs/{pid3}/{job['id']}/result", headers={**LT, "Content-Type": "application/octet-stream"}, data=noaudio.read_bytes())
    check("resultado Motion sem áudio rejeitado", r.status_code == 400, r.status_code)
    # Motion failure → automatic run gets a final state, not "done".
    # Expired lease: the job is reaped on the next claim, and the old worker can no longer publish.
    item = studio.load(DATA / pid3)["motion_job"]; item["lease_until"] = time.time() - 1
    studio.change(DATA / pid3, motion_job=item)
    r = client.post("/api/studio/claim", headers=HDR)
    if r.status_code == 200:  # the claim may hand out the next queued job: release it so FFmpeg is not held
        nj = r.get_json()
        client.post(f"/api/studio/jobs/{nj['project']}/{nj['id']}/error", headers={**HDR, "X-Lease-Token": nj["lease_token"]}, json={"error": "liberado pelo teste"})
    obj = client.get(f"/api/creative/{pid3}", headers=AUTH).get_json()
    check("reserva expirada encerrada (expired → motion_failed)", obj["motion_job"]["status"] == "expired"
          and obj["auto_run"]["status"] == "motion_failed", (obj["motion_job"]["status"], obj["auto_run"]["status"]))
    r = client.post(f"/api/studio/jobs/{pid3}/{job['id']}/error", headers=LT, json={"error": "teste"})
    check("worker com reserva vencida não publica", r.status_code == 409, r.status_code)
    obj = client.get(f"/api/creative/{pid3}", headers=AUTH).get_json()
    # _after_render from the public API must not bypass the busy check.
    studio.change(DATA / pid3, status="rendering")
    r = client.post("/api/studio/jobs", headers=HDR, json={"project": pid3, "source": "preview", "_after_render": True})
    check("_after_render pela API pública ignorado", r.status_code == 409, r.status_code)
    studio.change(DATA / pid3, status="preview_ready")
    # Re-run with vision: cached observations are reused, nothing re-sent for the same frames.
    before = len(CALLS)
    client.post(f"/api/auto/{pid3}", headers=HDR, json={"mode": "social", "consent_vision": True, "consent_text_ai": True, "render": "preview"})
    obj = wait(pid3, 400)
    vis = [s for s in obj["auto_run"]["steps"] if s["agent"] == "vision"][0]
    check("auto preserva plano anterior no histórico", any((DATA / pid3 / "plan-history").glob("*.json")))
    check("cache do Vision reutilizado", vis["output"]["cache"] > 0 and not any(isinstance(c["messages"][-1]["content"], list) for c in CALLS[before:]), vis)
    # Same pipeline with no AI gateway: everything must fall back locally and still render.
    saved = os.environ.pop("AI_BASE_URL")
    r = create("Auto local", fmt="16:9", duration=9)
    pid4 = r.get_json()["id"]
    client.post(f"/api/auto/{pid4}", headers=HDR, json={"mode": "cinematic", "render": "export", "cta": "Fale com a CENA"})
    obj = wait(pid4, 400)
    run_ = obj.get("auto_run", {})
    steps = {s["agent"]: s["status"] for s in run_.get("steps", [])}
    check("auto local concluído", obj["status"] == "ready" and run_.get("status") == "done", steps)
    check("auto local sem IA declarado", steps.get("script") == "fallback" and steps.get("vision") == "fallback", steps)
    check("auto CTA na cartela final da marca", (obj.get("end_card") or {}).get("cta") == "Fale com a CENA" and obj["plan"]["cortes"][-1]["texto"] != "Fale com a CENA", obj.get("end_card"))
    trt = obj["plan"].get("tratamento") or {}
    cuts_ = obj["plan"]["cortes"]
    check("tratamento criativo em todos os cortes", trt.get("modo") == "cinematic" and all(c.get("movimento") for c in cuts_)
          and all(c.get("transicao") for c in cuts_), [(c.get("movimento"), c.get("transicao")) for c in cuts_])
    check("variedade: movimentos não se repetem em sequência", all(a["movimento"] != b["movimento"] or a["movimento"] == "static" for a, b in zip(cuts_, cuts_[1:])))
    check("exportação criativa com duração exata", abs(float(probe(DATA / pid4 / "export.mp4")["format"]["duration"]) - obj["plan"]["duracao"]) < 0.15,
          (probe(DATA / pid4 / "export.mp4")["format"]["duration"], obj["plan"]["duracao"]))
    check("último corte (CTA) legível: ≥ mínimo do modo", obj["plan"]["cortes"][-1]["duracao"] >= 1.6, obj["plan"]["cortes"][-1]["duracao"])
    check("auto export 1920x1080", probe(DATA / pid4 / "export.mp4")["streams"][0]["width"] == 1920)
    os.environ["AI_BASE_URL"] = saved
    r = client.post(f"/api/auto/{pid3}", headers=HDR, json={"mode": "invalido"})
    check("auto modo inválido", r.status_code == 400)
    r = client.post(f"/api/auto/{pid3}", headers=HDR, json={"mode": ["social"]})
    check("auto modo com tipo inválido", r.status_code == 400, r.status_code)
    # Without consent, the gateway is configured but receives nothing.
    before = len(CALLS)
    client.post(f"/api/auto/{pid4}", headers=HDR, json={"mode": "social", "render": "preview"})
    obj = wait(pid4, 400)
    check("auto sem consentimento não chama IA", len(CALLS) == before and obj["auto_run"]["status"] == "done", len(CALLS) - before)
    # Reviewer rejection keeps the previously delivered export untouched.
    exp = DATA / pid4 / "export.mp4"
    stamp = exp.stat().st_mtime_ns
    import auto as _auto
    real_qc = _auto.qc
    _auto.qc = lambda *a, **k: (False, ["reprovação simulada"])
    client.post(f"/api/auto/{pid4}", headers=HDR, json={"mode": "cinematic", "render": "export"})
    obj = wait(pid4, 400)
    _auto.qc = real_qc
    check("Reviewer reprova → exportação anterior preservada", exp.stat().st_mtime_ns == stamp and obj["auto_run"]["status"] == "rejected"
          and obj.get("export_candidate") and (DATA / pid4 / "export-candidate.mp4").is_file(), obj["auto_run"]["status"])
    check("vídeo reprovado disponível para diagnóstico", client.get(f"/api/projects/{pid4}/media/export-candidate", headers=AUTH).status_code == 200)
    # Insufficient footage: requested 60 s from ~15 s of clips → Reviewer must not approve.
    r = create("Curto", fmt="1:1", duration=60)
    pid5 = r.get_json()["id"]
    client.post(f"/api/auto/{pid5}", headers=HDR, json={"mode": "cinematic", "render": "preview"})
    obj = wait(pid5, 400)
    check("duração insuficiente reprovada pelo Reviewer", obj["auto_run"]["status"] == "rejected" and not (DATA / pid5 / "preview.mp4").is_file(),
          obj["auto_run"]["status"])

    # Supersede with a queued opening: the old queued job is cancelled and the new opening enters the queue.
    r = create("Auto marca", fmt="9:16", duration=6)
    pid6 = r.get_json()["id"]
    client.post(f"/api/auto/{pid6}", headers=HDR, json={"mode": "social", "brand": brand, "render": "preview"})
    first = wait(pid6, 400)
    old_job = first.get("motion_job", {}).get("id")
    client.post(f"/api/auto/{pid6}", headers=HDR, json={"mode": "social", "brand": brand, "render": "preview"})
    obj = wait(pid6, 400)
    check("execução substituída cancela abertura antiga e enfileira a nova",
          obj["auto_history"][-1]["status"] == "superseded" and obj["motion_job"]["id"] != old_job
          and obj["motion_job"]["status"] == "queued" and obj["auto_run"]["status"] == "awaiting_motion",
          (obj["auto_run"]["status"], obj.get("motion_job", {}).get("status")))

    # Real worker end to end over HTTP: fake HyperFrames CLI, heartbeat, upload, CSRF rotation mid-job.
    from werkzeug.serving import make_server
    http = make_server("127.0.0.1", 0, studio.app, threaded=True)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    tools = Path(tempfile.mkdtemp(prefix="cena-worker-"))
    (tools / "gsap.min.js").write_text("/* stub */")
    cli = tools / "hyperframes"
    cli.write_text("#!/bin/sh\n# fake renderer: signals the test, waits, then copies the footage as the output\n"
                   f"touch {tools}/rendering\nsleep 2\ncp footage.mp4 \"$4\"\n")
    cli.chmod(0o755)
    def rotate():
        # Simulates a Studio restart mid-job: the worker's cached CSRF becomes stale before the upload.
        for _ in range(600):
            if (tools / "rendering").exists():
                studio.TOKEN = "rotated" + studio.TOKEN[7:]; studio.app.config["CSRF_TOKEN"] = studio.TOKEN; return
            time.sleep(0.05)
    threading.Thread(target=rotate, daemon=True).start()
    # Exclusive worker credential: valid for worker endpoints only.
    import workertoken
    wtoken = workertoken.issue(DATA)
    BW = {"Authorization": "Bearer " + wtoken}
    check("credencial do worker acessa endpoint do worker", client.get("/api/studio/worker", headers=BW).status_code == 200)
    check("credencial do worker não acessa projetos", client.get("/api/projects", headers=BW).status_code == 403)
    check("credencial do worker não acessa o painel", client.get("/", headers=BW).status_code == 403)
    check("credencial inválida recusada", client.get("/api/studio/worker", headers={"Authorization": "Bearer x" * 3}).status_code == 403)
    env_pw = {**os.environ, "CENA_STUDIO_WORKER_PASSWORD_B64": base64.b64encode(PASSWORD.encode()).decode()}
    env = {**os.environ, "CENA_STUDIO_WORKER_TOKEN": wtoken}
    env.pop("CENA_STUDIO_WORKER_PASSWORD_B64", None)

    logs = []
    for _ in range(4):  # oldest queued job first: drain until this project's opening is delivered
        w = subprocess.run([sys.executable, str(REPO / "scripts" / "motion_worker.py"), "--url", f"http://127.0.0.1:{http.server_port}",
                            "--gsap", str(tools / "gsap.min.js"), "--cli", str(cli), "--once"], env=env_pw, capture_output=True, text=True, timeout=300)
        logs.append(w.stdout[-200:] + w.stderr[-200:])
        if client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()["motion_job"]["status"] != "queued": break
    for _ in range(600):  # the joined final video is produced by the FFmpeg queue after the upload
        obj = client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()
        if obj["motion_job"]["status"] not in ("finalizing", "running", "queued") and obj["status"] not in ("queued", "rendering", "analyzing"): break
        time.sleep(0.2)
    check("HyperFrames recebe só a janela da abertura", obj["motion_job"]["duration"] <= 4.0 and obj["motion_job"]["full_duration"] > 5,
          (obj["motion_job"]["duration"], obj["motion_job"].get("full_duration")))
    final = DATA / pid6 / "motion" / obj["motion_job"]["id"] / "final.mp4"
    fd = float(probe(final)["format"]["duration"]) if final.is_file() else 0
    check("vídeo final = abertura + restante, duração completa", abs(fd - obj["motion_job"]["full_duration"]) < 0.5, (fd, obj["motion_job"], obj.get("status"), obj.get("error")))
    dl = (obj.get("deliverable") or {}).get("preview", {})
    check("manifesto de entrega aponta para o vídeo final aprovado", dl.get("source") == "hyperframes" and dl.get("qc_passed"), dl)
    served = client.get(f"/api/projects/{pid6}/media/preview", headers=AUTH)
    check("download principal entrega o final com abertura", served.status_code == 200 and len(served.data) == final.stat().st_size, served.status_code)
    raw = client.get(f"/api/projects/{pid6}/media/preview?raw=1", headers=AUTH)
    check("versão FFmpeg continua acessível (?raw=1)", raw.status_code == 200 and len(raw.data) == (DATA / pid6 / "preview.mp4").stat().st_size)
    check("worker real: CSRF trocado durante o job e upload repetido", studio.TOKEN.startswith("rotated"), studio.TOKEN[:8])
    check("worker real: abertura entregue e validada", obj["motion_job"]["status"] == "ready" and obj["auto_run"]["status"] == "done",
          (obj["motion_job"].get("status"), obj["auto_run"]["status"], logs))
    http.shutdown()
    HDR["X-Studio-CSRF"] = studio.TOKEN  # the worker test rotated the token

    # Retention: only unreferenced generated files go; current/delivered artifacts and originals stay.
    before_orig = sorted(x.name for x in (DATA / pid6 / "originals").iterdir())
    import gate as _g2
    _g2._state["owner"] = "ffmpeg"
    check("limpeza recusada com processamento ativo", client.post("/api/system/cleanup", headers=HDR).status_code == 409)
    _g2.release_ffmpeg()
    prev = client.get("/api/system/cleanup", headers=AUTH).get_json()
    check("limpeza encontra arquivos gerados sem uso", prev["items"] > 0, prev)
    r = client.post("/api/system/cleanup", headers=HDR).get_json()
    obj = client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()
    check("limpeza preserva abertura atual, entrega e originais",
          (DATA / pid6 / "motion" / obj["motion_job"]["id"] / "final.mp4").is_file()
          and client.get(f"/api/projects/{pid6}/media/preview", headers=AUTH).status_code == 200
          and sorted(x.name for x in (DATA / pid6 / "originals").iterdir()) == before_orig
          and client.get("/api/system/cleanup", headers=AUTH).get_json()["items"] == 0, (r, obj["motion_job"]["id"]))
    # A new FFmpeg version of the preview retires the old delivered final (no stale opening on a new edit).
    client.post(f"/api/projects/{pid6}/preview", headers=HDR)
    obj = wait(pid6, 400)
    check("nova prévia FFmpeg aposenta a entrega anterior", "preview" not in (obj.get("deliverable") or {}), obj.get("deliverable"))
    # Opening made over an outdated base: the preview is re-rendered while the worker holds the job.
    r = client.post("/api/studio/jobs", headers=HDR, json={"project": pid6, "source": "preview", "title": "Versão antiga"})
    check("abertura manual preparada pela fila FFmpeg (não no request)", r.get_json().get("status") == "preparing" and motion_ready(pid6) == "queued", r.data[:200])
    j = client.post("/api/studio/claim", headers=HDR).get_json()
    check("job da abertura reservado", j and j["project"] == pid6, j)
    client.post(f"/api/projects/{pid6}/preview", headers=HDR)          # waits for the motion slot (gate)
    time.sleep(1)
    check("re-render espera o worker liberar o processador", client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()["status"] == "queued")
    foot = (DATA / pid6 / "motion" / j["id"] / "footage.mp4").read_bytes()
    r = client.post(f"/api/studio/jobs/{pid6}/{j['id']}/result", headers={**HDR, "X-Lease-Token": j["lease_token"], "Content-Type": "application/octet-stream"}, data=foot)
    check("resultado aceito (abertura entregue)", r.status_code == 200, r.data[:200])
    for _ in range(600):
        obj = client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()
        if obj["motion_job"]["status"] != "finalizing" and obj["status"] not in ("queued", "rendering", "analyzing"): break
        time.sleep(0.2)
    # Cancelling a running opening: the lease is revoked and the worker kills the render within a heartbeat.
    slow = tools / "hyperframes-slow"
    slow.write_text(f"#!/bin/sh\ntouch {tools}/slow-started\nsleep 60\ncp footage.mp4 \"$4\"\n"); slow.chmod(0o755)
    wait(pid6, 400)
    client.post("/api/studio/jobs", headers=HDR, json={"project": pid6, "source": "preview", "title": "Cancelar"})
    motion_ready(pid6)
    http2 = make_server("127.0.0.1", 0, studio.app, threaded=True)
    threading.Thread(target=http2.serve_forever, daemon=True).start()
    wp = subprocess.Popen([sys.executable, str(REPO / "scripts" / "motion_worker.py"), "--url", f"http://127.0.0.1:{http2.server_port}",
                           "--gsap", str(tools / "gsap.min.js"), "--cli", str(slow), "--once"],
                          env={**env, "CENA_WORKER_HEARTBEAT": "1"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(200):
        if (tools / "slow-started").exists(): break
        time.sleep(0.1)
    mj = studio.load(DATA / pid6)["motion_job"]; jid = mj["id"]
    check("bundle com credencial do worker exige a reserva", client.get(f"/api/studio/jobs/{pid6}/{jid}/bundle", headers=BW).status_code == 409)
    check("bundle com reserva vigente liberado", client.get(f"/api/studio/jobs/{pid6}/{jid}/bundle", headers={**BW, "X-Lease-Token": mj["lease_token"]}).status_code == 200)
    t_cancel = time.time()
    r = client.post(f"/api/studio/jobs/{pid6}/{jid}/cancel", headers=HDR)
    st_now = client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()["motion_job"]["status"]
    import gate as _g
    check("cancelamento mantém CPU reservada até o worker parar (cancelling)", st_now == "cancelling" and _g.motion_running(DATA), st_now)
    try: out, _ = wp.communicate(timeout=30)
    except subprocess.TimeoutExpired: wp.kill(); out = "timeout"
    check("worker confirma parada e libera a reserva", not _g.motion_running(DATA))
    check("cancelar abertura em execução interrompe o worker", r.status_code == 200 and time.time() - t_cancel < 15
          and "revogada" in out and client.get(f"/api/creative/{pid6}", headers=AUTH).get_json()["motion_job"]["status"] == "cancelled", (r.status_code, out[-300:]))
    http2.shutdown()
    check("abertura sobre versão anterior não é publicada", obj["motion_job"].get("stale") is True and "preview" not in (obj.get("deliverable") or {}),
          (obj["motion_job"].get("status"), obj["motion_job"].get("stale"), obj.get("deliverable")))

# CENA Music: a soundtrack with known tempo → cuts land on the beat.
import math as _m, struct as _st, wave as _wv
trk = work / "trilha-120.wav"
with _wv.open(str(trk), "wb") as wv:
    wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(22050)
    frames = bytearray()
    for n_ in range(22050 * 14):
        t_ = n_ / 22050; ph = (t_ - 0.25) % 0.5 if t_ >= 0.25 else 1
        v_ = (0.7 * _m.exp(-ph * 35) * _m.sin(2 * _m.pi * 80 * t_) if ph < 0.25 else 0) + 0.04 * _m.sin(2 * _m.pi * 330 * t_)
        frames += _st.pack("<h", int(v_ * 30000))
    wv.writeframes(bytes(frames))
files = {"name": "Com trilha", "style": "High Energy", "look": "Natural", "format": "9:16", "duration": "10", "prompt": "",
         "videos": [(c.open("rb"), c.name) for c in clips], "music": (trk.open("rb"), "trilha-120.wav")}
r = client.post("/api/projects", headers=HDR, data=files, content_type="multipart/form-data")
pm = r.get_json()["id"]
client.post(f"/api/auto/{pm}", headers=HDR, json={"mode": "social", "render": "preview", "cta": "Agende já"})
obj = wait(pm, 400)
mus = obj.get("music_info") or {}
steps = {s_["agent"]: s_["status"] for s_ in obj["auto_run"]["steps"]}
check("CENA Music detecta o andamento (120 BPM)", abs((mus.get("bpm") or 0) - 120) < 1.5 and steps.get("music") == "done", (mus.get("bpm"), steps.get("music")))
ends, t_ = [], 0.0
for c in obj["plan"]["cortes"][:-1]:
    t_ += c["duracao"]; ends.append(t_)
beats = mus.get("beats") or []
offbeat = [round(e, 3) for e in ends if beats and min(abs(e - b) for b in beats + [beats[-1] + k * 0.5 for k in range(1, 30)]) > 0.04]
check("cortes caem na batida da trilha", ends and not offbeat, (offbeat, ends[:6]))
check("auto com trilha concluído e publicado", obj["auto_run"]["status"] == "done" and obj["status"] == "preview_ready", obj["auto_run"]["status"])
html_ = client.get(f"/project/{pm}", headers=AUTH)
ok = html_.status_code == 200 and html_.get_data(as_text=True).count("<script") == html_.get_data(as_text=True).count("</script>")
if ok and _node:
    for body in _re.findall(r"<script[^>]*>(.*?)</script>", html_.get_data(as_text=True), _re.S):
        tf = Path(tempfile.mktemp(suffix=".js")); tf.write_text(body)
        ok = ok and subprocess.run([_node, "--check", str(tf)], capture_output=True).returncode == 0
        tf.unlink()
check("página do projeto e scripts", ok)
th = client.get(f"/api/projects/{pm}/thumb.jpg", headers=AUTH)
check("pôster do projeto", th.status_code == 200 and th.data[:2] == b"\xff\xd8")
ct = client.get(f"/api/projects/{pm}/cut/0.jpg", headers=AUTH)
check("miniatura de corte para a timeline", ct.status_code == 200 and ct.data[:2] == b"\xff\xd8")
check("miniatura de corte inexistente → 404", client.get(f"/api/projects/{pm}/cut/999.jpg", headers=AUTH).status_code == 404)
st = client.get("/api/system/status", headers=AUTH).get_json()
check("status leve do cabeçalho", set(st) >= {"busy", "queue", "worker", "ai"}, st)

# Cancelling FFmpeg work: queued and running tasks stop; delivered files are untouched.
r = create("Cancelar FFmpeg", fmt="16:9", duration=12)
pc = r.get_json()["id"]
client.post(f"/api/projects/{pc}/plan", headers=HDR); wait(pc)
client.post(f"/api/projects/{pc}/export", headers=HDR); obj = wait(pc)
stamp = (DATA / pc / "export.mp4").stat().st_mtime_ns
client.post(f"/api/projects/{pc}/plan", headers=HDR)
client.post(f"/api/projects/{pc}/export", headers=HDR)
r = client.post(f"/api/projects/{pc}/cancel", headers=HDR)
obj = wait(pc)
check("cancelar processamento FFmpeg", r.status_code == 200 and obj["status"] in ("planned", "ready") and "cancelado" in (obj.get("warning") or "").lower()
      and (DATA / pc / "export.mp4").stat().st_mtime_ns == stamp and not list((DATA / pc).glob("work-*")), (r.status_code, obj["status"], obj.get("warning")))
check("cancelar sem processamento → 409", client.post(f"/api/projects/{pc}/cancel", headers=HDR).status_code == 409)
import gate as _g3
_g3._state["owner"] = "maintenance"          # hold the slot: the task will be waiting for the gate
client.post(f"/api/projects/{pc}/export", headers=HDR)
time.sleep(1.5)
r = client.post(f"/api/projects/{pc}/cancel", headers=HDR)
_g3._state["owner"] = None
obj = wait(pc)
check("cancelar enquanto espera o gate", r.status_code == 200 and "cancelado" in (obj.get("warning") or "").lower() and obj["status"] != "error", (obj["status"], obj.get("warning")))
import auto as _auto2
real_qc = _auto2.qc
def slow_qc(*a, **k):
    studio.executor.run(["sleep", "5"])  # a long Reviewer step, cancellable like the real ffmpeg checks
    return real_qc(*a, **k)
_auto2.qc = slow_qc
stamp = (DATA / pc / "export.mp4").stat().st_mtime_ns
client.post(f"/api/auto/{pc}", headers=HDR, json={"mode": "commercial", "render": "export"})
for _ in range(600):
    o = client.get(f"/api/creative/{pc}", headers=AUTH).get_json()
    if any(s_["agent"] == "reviewer" and s_["status"] == "running" for s_ in (o.get("auto_run") or {}).get("steps", [])): break
    time.sleep(0.1)
r = client.post(f"/api/projects/{pc}/cancel", headers=HDR)
obj = wait(pc); _auto2.qc = real_qc
check("cancelar durante o Reviewer não publica", r.status_code == 200 and obj["auto_run"]["status"] == "cancelled"
      and (DATA / pc / "export.mp4").stat().st_mtime_ns == stamp, (obj["auto_run"]["status"], obj["status"]))

# P0-03 (v0.6.1): manual export — a cancel that lands after FFmpeg finished but before publication never publishes.
real_mix = studio.mix_effects
def _cancel_then_mix(*a, **k):
    out = real_mix(*a, **k)
    with studio.executor._LOCK: studio.executor._STATE["cancel"] = True   # the cancel arrives right here
    return out
studio.mix_effects = _cancel_then_mix
stamp = (DATA / pc / "export.mp4").stat().st_mtime_ns
client.post(f"/api/projects/{pc}/export", headers=HDR); obj = wait(pc)
studio.mix_effects = real_mix
check("exportação manual: cancelamento antes da publicação não publica", (DATA / pc / "export.mp4").stat().st_mtime_ns == stamp, obj.get("status"))
client.post(f"/api/projects/{pc}/export", headers=HDR); obj = wait(pc)
man = obj.get("manifest_export") or {}
dur = float(probe(DATA / pc / "export.mp4").get("format", {}).get("duration", 0)) if (DATA / pc / "export.mp4").is_file() else 0
check("manifesto de renderização gravado e igual à duração real", man.get("frames") and abs(man["frames"] / 30 - dur) < 0.1, (man.get("frames"), dur))
check("versão do vídeo para o player", bool(obj.get("version_export")))
ct = client.get(f"/api/projects/{pc}/cut/0.jpg?v=export", headers=AUTH)
check("miniatura pela timeline renderizada", ct.status_code == 200 and ct.data[:2] == b"\xff\xd8")

# A02: a cancel arriving between check() and the subprocess registration must still stop the process.
import executor as _ex
def _late_cancel():
    _ex.begin("late-cancel-test")
    real_check = _ex.check
    _ex.check = lambda: None
    with _ex._LOCK: _ex._STATE["cancel"] = True   # cancel lands before the process is registered
    t = time.time()
    try: _ex.run_capture(["sleep", "5"])
    except Exception: pass
    _ex.check = real_check
    _late_cancel.elapsed = time.time() - t
    _ex.end()
th = threading.Thread(target=_late_cancel, name=_ex.WORKER_THREAD); th.start(); th.join()
check("cancelamento entre check() e registro do processo interrompe o processo", _late_cancel.elapsed < 2, round(_late_cancel.elapsed, 2))
def _promote_after_cancel():
    _ex.begin("promote-test")
    with _ex._LOCK: _ex._STATE["cancel"] = True
    try:
        with _ex.promoting(): _promote_after_cancel.published = True
    except _ex.Cancelled: _promote_after_cancel.published = False
    _ex.end()
th = threading.Thread(target=_promote_after_cancel, name=_ex.WORKER_THREAD); th.start(); th.join()
check("promoção depois de cancelar não publica", _promote_after_cancel.published is False)

server.shutdown()
print()
print(f"{'OK' if not FAILED else 'FALHAS: ' + ', '.join(FAILED)}  ·  dados em {DATA}")
sys.exit(1 if FAILED else 0)
