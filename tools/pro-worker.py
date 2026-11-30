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
    args = ap.parse_args()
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
    opener = urllib.request.build_opener(NoRedirect())
    def call(path, method="GET", data=None, length=None):
        headers = {"Authorization": "Bearer " + token}
        if length is not None:
            headers.update({"Content-Length": str(length), "Content-Type": "application/octet-stream"})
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
        try:
            bundle = work/"input.zip"
            with call(base+"/bundle") as response, bundle.open("xb") as f:
                shutil.copyfileobj(response, f)
            # The agent receives no worker credential through its environment or command line.
            env = {k:v for k,v in os.environ.items() if not k.startswith("CENA_PRO_WORKER")}
            proc = subprocess.Popen([os.sys.executable, str(runner), str(bundle), "--work-root", str(work), "--headless"],
                                    cwd=work, env=env, start_new_session=True)
            try:
                code = proc.wait(timeout=90*60)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                raise RuntimeError("Limite de execução atingido")
            videos = list(work.glob("cena-pro-*/CENA-FINAL.mp4"))
            if code or len(videos) != 1 or videos[0].is_symlink() or not videos[0].is_file() or work not in videos[0].resolve().parents:
                raise RuntimeError("Claude não entregou um candidato final no local contratado")
            with videos[0].open("rb") as f, call(base+"/result", "POST", f, videos[0].stat().st_size) as response:
                result = json.load(response)
            print("Candidato recebido:", result["version"], "— arquivos preservados em", work, flush=True)
        except Exception as exc:
            print("Tarefa falhou:", type(exc).__name__, "— confira", work, flush=True)
            try:
                with call(base+"/error", "POST", b""):
                    pass
            except Exception:
                print("Não foi possível comunicar a falha; a reserva expira.", flush=True)
            if args.once:
                return 1
        if args.once:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
