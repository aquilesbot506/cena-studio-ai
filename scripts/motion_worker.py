#!/usr/bin/env python3
"""Run on a trusted workstation with the HyperFrames CLI and GSAP installed."""
import argparse
import base64
import getpass
import json
import os
import shutil
import subprocess
import tempfile
import signal
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

parser=argparse.ArgumentParser(description="CENA Studio AI — worker HyperFrames")
parser.add_argument("--url",default="http://127.0.0.1:13100")
parser.add_argument("--user",default="admin")
parser.add_argument("--gsap",default=str(Path.home()/".local/share/cena-studio-motion/node_modules/gsap/dist/gsap.min.js"))
parser.add_argument("--cli",default="hyperframes",help="Caminho ou comando HyperFrames instalado")
parser.add_argument("--once",action="store_true")
args=parser.parse_args()
base=args.url.rstrip("/")
url=urllib.parse.urlsplit(base)
if url.scheme!="https" and not (url.scheme=="http" and url.hostname in ("127.0.0.1","localhost","::1")):
    parser.error("Use HTTPS ou HTTP em loopback/túnel SSH")
if not Path(args.gsap).is_file(): parser.error("GSAP local não encontrado. Consulte MOTION.md.")
if not shutil.which(args.cli): parser.error("CLI HyperFrames não encontrada no PATH. Use --cli.")
_token=os.getenv("CENA_STUDIO_WORKER_TOKEN","").strip()
if _token:
    # Exclusive worker credential (preferred): valid only for the worker endpoints.
    auth="Bearer "+_token
else:
    _b64=os.getenv("CENA_STUDIO_WORKER_PASSWORD_B64","")
    password=(base64.b64decode(_b64).decode() if _b64 else os.getenv("CENA_STUDIO_WORKER_PASSWORD")) or getpass.getpass("Senha do Studio: ")
    auth="Basic "+base64.b64encode((args.user+":"+password).encode()).decode()
csrf=""

LEASE={}  # fencing token of the job this worker currently holds
REVOKED=threading.Event()  # set when the Studio revoked our lease (job cancelled or expired)

def _open(path,method,data,kind,length,timeout):
    headers={"Authorization":auth}
    if LEASE.get("token") and "/api/studio/jobs/" in path: headers["X-Lease-Token"]=LEASE["token"]
    if method!="GET": headers["X-Studio-CSRF"]=csrf
    if kind: headers["Content-Type"]=kind
    if length is not None: headers["Content-Length"]=str(length)
    return urllib.request.urlopen(urllib.request.Request(base+path,data=data,method=method,headers=headers),timeout=timeout)

def req(path,method="GET",data=None,kind=None,length=None,timeout=120,reopen=None):
    """Request with one controlled retry after 403: the Studio issues a new CSRF token when it restarts.
    For streamed uploads pass `reopen`, a callable returning a fresh stream, so the retry re-sends the file."""
    global csrf
    try:
        return _open(path,method,data,kind,length,timeout)
    except urllib.error.HTTPError as e:
        if e.code!=403 or method=="GET": raise
        with _open("/api/studio/worker","GET",None,None,None,30) as r: csrf=json.loads(r.read())["csrf"]
        if reopen: data=reopen()
        return _open(path,method,data,kind,length,timeout)

def post(path,obj):
    with req(path,"POST",json.dumps(obj).encode(),"application/json") as r:
        return json.loads(r.read()) if r.status!=204 else None

def execute(job):
    path="/api/studio/jobs/"+job["project"]+"/"+job["id"]
    LEASE["token"]=job.get("lease_token",""); REVOKED.clear()
    stop=threading.Event()
    def pulse():
        # Presence for the whole job (download, render, upload): keeps the lease fresh and the dashboard accurate.
        # A refused heartbeat (409) means the lease was revoked or expired: stop rendering.
        while not stop.wait(float(os.getenv("CENA_WORKER_HEARTBEAT","15"))):
            try: req(path+"/heartbeat","POST",b"{}","application/json",timeout=20).close()
            except urllib.error.HTTPError as e:
                if e.code==409: REVOKED.set(); return
            except Exception: pass
    threading.Thread(target=pulse,daemon=True).start()
    try:
        _execute(job,path)
    finally:
        stop.set()

def _execute(job,path):
    with tempfile.TemporaryDirectory(prefix="cena-motion-") as d:
        folder=Path(d); archive=folder/"project.zip"
        with req(path+"/bundle",timeout=900) as r, archive.open("wb") as out:
            shutil.copyfileobj(r,out,1024*1024)
        with zipfile.ZipFile(archive) as z:
            allowed={"index.html","footage.mp4","logo.png","README.txt"}
            if not set(z.namelist())<=allowed or not {"index.html","footage.mp4"}<=set(z.namelist()):
                raise RuntimeError("Bundle inesperado")
            for name in z.namelist():
                with z.open(name) as inp,(folder/name).open("wb") as out: shutil.copyfileobj(inp,out,1024*1024)
        archive.unlink()
        shutil.copyfile(args.gsap,folder/"gsap.min.js")
        output=folder/"motion.mp4"
        print("Renderizando:",job["title"],flush=True)
        # Allowlist: the renderer gets only what it needs, never credentials from the user's environment.
        keep=("PATH","HOME","LANG","LC_ALL","TMPDIR","XDG_RUNTIME_DIR","XDG_CACHE_HOME","USER","LOGNAME","SHELL","TZ")
        env={k:os.environ[k] for k in keep if k in os.environ}
        env.update({"HYPERFRAMES_NO_TELEMETRY":"1","DO_NOT_TRACK":"1"})
        proc=subprocess.Popen([args.cli,"render",".","--output",str(output),"--fps","30","--quality",
                               "draft" if job["source"]=="preview" else "standard","--workers","1"],
                              cwd=folder,env=env,start_new_session=True)
        started=time.time()
        while proc.poll() is None:
            if REVOKED.is_set() or time.time()-started>3600:
                # Kill the whole process group (Chrome children included).
                try: os.killpg(proc.pid,signal.SIGTERM); proc.wait(15)
                except Exception: os.killpg(proc.pid,signal.SIGKILL)
                raise RuntimeError("Renderização interrompida: reserva revogada" if REVOKED.is_set() else "Tempo limite do HyperFrames excedido")
            time.sleep(1)
        if proc.returncode: raise RuntimeError(f"HyperFrames terminou com código {proc.returncode}")
        if not output.is_file(): raise RuntimeError("CLI não gerou o vídeo")
        streams=[]
        def reopen():
            f=output.open("rb"); streams.append(f); return f
        try:
            with req(path+"/result","POST",reopen(),"application/octet-stream",output.stat().st_size,900,reopen=reopen) as r:
                print("Resultado enviado:",json.loads(r.read())["status"],flush=True)
        finally:
            for f in streams: f.close()

with req("/api/studio/worker") as r:
    csrf=json.loads(r.read())["csrf"]
print("Worker conectado. Aguardando tarefas.",flush=True)
while True:
    try:
        job=post("/api/studio/claim",{})
    except urllib.error.HTTPError as e:
        if e.code in (401,403):
            time.sleep(5)  # wrong/rotated credential: retry slowly, never spin
            try:
                with req("/api/studio/worker") as r: csrf=json.loads(r.read())["csrf"]
            except urllib.error.HTTPError as again:
                print("Credencial recusada pelo Studio (HTTP %d)."%again.code,flush=True)
            continue
        raise
    if job:
        try: execute(job)
        except Exception as e:
            print("Falha:",str(e),flush=True)
            if REVOKED.is_set(): print("Tarefa cancelada no Studio; nada a registrar.",flush=True)
            else:
              try: post("/api/studio/jobs/"+job["project"]+"/"+job["id"]+"/error",{"error":str(e)})
              except Exception as notify: print("Falha ao registrar erro:",str(notify),flush=True)
        LEASE.clear()
    if args.once: break
    if not job: time.sleep(5)
