#!/usr/bin/env python3
"""Poll the PRO queue from a dedicated, compatible licensed editing workstation."""
import argparse
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import queue
import threading
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Redirecionamento recusado; configure a URL HTTPS final.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", required=True, help="URL HTTPS do Studio, ou HTTP via túnel local")
    ap.add_argument("--token-file", required=True, type=Path)
    ap.add_argument("--work-root", type=Path, default=Path.home()/"CENA-PRO-worker")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--docker", action="store_true", help="Run a fresh restricted local editor container per job")
    ap.add_argument("--omniroute-key-file", type=Path)
    ap.add_argument("--model", default="antigravity/claude-sonnet-4-6")
    args = ap.parse_args()
    if args.docker and (not args.omniroute_key_file or os.getuid() != 1000):
        ap.error("Docker mode requires --omniroute-key-file and UID 1000")
    if args.docker and not os.path.ismount("/mnt/cena-arquivos"):
        ap.error("Disco de projetos não montado")
    url = args.url.rstrip("/")
    u = urlsplit(url)
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.path or not (
        u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"))
    ):
        ap.error("Use HTTPS ou túnel HTTP local, sem caminho nem credenciais na URL.")
    token = args.token_file.read_text().strip()
    if not token:
        ap.error("Credencial vazia")
    args.work_root = args.work_root.expanduser().resolve()
    args.work_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    runner = Path(__file__).resolve().with_name("pro-runner.py")
    if args.docker:
        key = args.omniroute_key_file.expanduser().read_text().strip()
        if not key: ap.error("Chave OmniRoute vazia")
        if Path("/mnt/cena-arquivos").resolve() not in args.work_root.parents:
            ap.error("Use --work-root dentro de /mnt/cena-arquivos")
        internal = subprocess.check_output(["docker","network","inspect","-f","{{.Internal}}","cena-pro-editor-net"], text=True).strip()
        if internal != "true": ap.error("Rede PRO não é interna")
    opener = urllib.request.build_opener(NoRedirect())
    def call(path, method="GET", data=None, length=None, extra_headers=None):
        headers = {"Authorization": "Bearer " + token}
        if length is not None:
            headers.update({"Content-Length": str(length), "Content-Type": "application/octet-stream"})
        headers.update(extra_headers or {})
        req = urllib.request.Request(url+path, method=method, data=data, headers=headers)
        return opener.open(req, timeout=180)
    while True:
        try:
            with call("/api/pro/worker/claim", "POST", b"") as response:
                job = json.load(response)["job"]
        except Exception as exc:
            print("Falha na consulta:", type(exc).__name__, flush=True)
            if args.once:
                return 1
            time.sleep(15)
            continue
        if not job:
            if args.once:
                return 0
            time.sleep(10)
            continue
        base = "/api/pro/worker/jobs/" + job["project"] + "/" + job["id"]
        work = Path(tempfile.mkdtemp(prefix="job-", dir=args.work_root))
        container_name = None
        proc = None
        failure_code="agent_failed"
        def progress(stage=None, tool=None, repair=None):
            payload=json.dumps({"stage":stage,"tool":tool,"repair":repair}).encode()
            req=urllib.request.Request(url+base+"/progress",method="POST",data=payload,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
            with opener.open(req,timeout=15) as resp:
                if json.load(resp).get("cancel"): raise RuntimeError("Cancelamento solicitado")
        def clean_container():
            if container_name:
                subprocess.run(["docker","rm","-f",container_name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30,check=False)
        def send_sample():
            samples=list(work.glob("cena-pro-*/CENA-SAMPLE.mp4"))
            if len(samples)!=1 or samples[0].is_symlink() or not samples[0].is_file() or work not in samples[0].resolve().parents: raise RuntimeError("Amostra ausente")
            with samples[0].open("rb") as f, call(base+"/sample","POST",f,samples[0].stat().st_size): pass
        try:
            progress("download")
            lut=runner.parent.parent/"static"/"luts"/"cena.cube"
            if lut.is_file(): shutil.copyfile(lut,work/"cena.cube")
            bundle = work/"input.zip"
            with call(base+"/bundle") as response, bundle.open("xb") as f:
                shutil.copyfileobj(response, f)
            # The agent receives no worker credential through its environment or command line.
            env = {k:v for k,v in os.environ.items() if not k.startswith("CENA_PRO_WORKER")}
            if args.docker:
                container_name = "cena-pro-job-" + job["id"]
                model=job.get("model") or args.model
                env.update(ANTHROPIC_AUTH_TOKEN=key, ANTHROPIC_MODEL=model)
                cmd = ["docker", "run", "--rm", "--init", "--name", container_name,
                       "--network", "cena-pro-editor-net", "--user", "1000:1000",
                       "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                       "--cpus", "2", "--memory", "4g", "--memory-swap", "4g", "--pids-limit", "512", "--shm-size", "512m",
                       "--mount", "type=bind,source="+str(work)+",target=/work",
                       "--mount", "type=bind,source="+str(runner)+",target=/opt/pro-runner.py,readonly",
                       "--env", "ANTHROPIC_AUTH_TOKEN", "--env", "ANTHROPIC_MODEL",
                       "--env", "ANTHROPIC_BASE_URL=http://omniroute:20128",
                       "--env", "ANTHROPIC_DEFAULT_SONNET_MODEL="+model,
                       "--env", "ANTHROPIC_DEFAULT_OPUS_MODEL="+model,
                       "--env", "ANTHROPIC_DEFAULT_HAIKU_MODEL="+model,
                       "--env", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
                       "--env", "HF_HUB_OFFLINE=1", "--env", "UV_OFFLINE=1",
                       "--env", "OMP_NUM_THREADS=2", "--env", "OPENBLAS_NUM_THREADS=2",
                       "cena-pro-editor:0.7.1-local", "python3", "/opt/pro-runner.py", "/work/input.zip",
                       "--work-root", "/work", "--headless", "--container-agent"]
            else:
                cmd = [os.sys.executable, str(runner), str(bundle), "--work-root", str(work), "--headless"]
            proc = subprocess.Popen(cmd, cwd=work, env=env, start_new_session=True, stdout=subprocess.PIPE, text=True, errors="replace", bufsize=1)
            events=queue.Queue(maxsize=300)
            def read_events():
                for line in proc.stdout:
                    line=line.strip()
                    if line.startswith(("CENA_STAGE ","CENA_TOOL ","CENA_REPAIR ","CENA_FAILURE ")) or line=="CENA_VALIDATED":
                        try: events.put(line,timeout=2)
                        except queue.Full: pass
            reader=threading.Thread(target=read_events,daemon=True)
            reader.start()
            deadline=time.monotonic()+90*60
            last_poll=0
            validated=False
            sample_sent=False
            while proc.poll() is None or reader.is_alive() or not events.empty():
                if time.monotonic()>deadline: raise RuntimeError("Limite de execução atingido")
                if time.monotonic()-last_poll>=10:
                    progress()
                    last_poll=time.monotonic()
                try: event=events.get(timeout=1)
                except queue.Empty: continue
                if event.startswith("CENA_STAGE "):
                    stage=event.split(" ",1)[1]
                    progress(stage)
                    print("Etapa:",stage,flush=True)
                    if stage=="final" and not sample_sent:
                        send_sample()
                        sample_sent=True
                elif event.startswith("CENA_TOOL "):
                    progress(tool=event.split(" ",1)[1])
                elif event.startswith("CENA_REPAIR "):
                    repair=event.split(" ",1)[1]
                    progress(repair=repair)
                    print("Reparo automático:",repair,flush=True)
                elif event.startswith("CENA_FAILURE "): failure_code=event.split(" ",1)[1]
                elif event=="CENA_VALIDATED": validated=True
            code=proc.wait()
            if args.docker and not validated: raise RuntimeError("Contrato editorial não validado")
            progress("upload")
            videos = list(work.glob("cena-pro-*/CENA-FINAL.mp4"))
            if code or len(videos) != 1 or videos[0].is_symlink() or not videos[0].is_file() or work not in videos[0].resolve().parents:
                raise RuntimeError("Claude não entregou um candidato final no local contratado")
            report_headers={}
            if args.docker:
                report=videos[0].parent/"technical-review.json"
                if report.is_symlink() or not report.is_file() or report.stat().st_size>8192: raise RuntimeError("Relatório técnico ausente")
                raw=json.dumps(json.loads(report.read_text()),ensure_ascii=True,separators=(",",":"))
                if len(raw)>4096: raise RuntimeError("Relatório técnico excede limite")
                report_headers["X-Cena-Pro-Review"]=raw
            with videos[0].open("rb") as f, call(base+"/result", "POST", f, videos[0].stat().st_size,report_headers) as response:
                result = json.load(response)
            print("Candidato recebido:", result["version"], "— arquivos preservados em", work, flush=True)
        except Exception as exc:
            clean_container()
            if proc and proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try: proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL); proc.wait()
            print("Tarefa falhou:", type(exc).__name__, "— confira", work, flush=True)
            try:
                with call(base+"/error", "POST", json.dumps({"code":failure_code}).encode(), extra_headers={"Content-Type":"application/json"}):
                    pass
            except Exception:
                print("Não foi possível comunicar a falha; a reserva expira.", flush=True)
            if args.once:
                return 1
        finally:
            clean_container()
        if args.once:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
