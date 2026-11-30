"""Motion Studio: trusted composition generation and authenticated CLI worker bridge."""
import hmac
import html
import json
import os
import re
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path
from flask import Blueprint, abort, jsonify, render_template, request, send_file, send_from_directory

MOTIONS = {"minimal": "Minimalista premium", "impact": "High Energy", "tech": "Technology Motion"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
BUSY = {"queued", "running"}
from gate import MOTION_LEASE as LEASE  # single lease constant shared with the render gate
OPENING_WINDOW = 4.0  # seconds rendered by HyperFrames (intro 3.5 s + fade); the rest is joined by FFmpeg

def safe_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value)

def accent(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("Cor deve usar formato #RRGGBB")
    return value.lower()

def motion(value):
    if value not in MOTIONS:
        raise ValueError("Estilo de motion inválido")
    return value

def dump(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def composition(width, height, duration, title, subtitle, color, style, logo):
    """Generate only trusted HTML; all supplied text is escaped, and CSS values validated."""
    color = accent(color)
    style = motion(style)
    title, subtitle = html.escape(title), html.escape(subtitle)
    intro = min(3.5, duration)
    logo_html = '<img id="brand-logo" src="logo.png" alt="Marca">' if logo else ""
    # Separate audio track keeps sound even though video is muted.
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width={width}, height={height}">
<script src="./gsap.min.js"></script>
<style>
body{{margin:0;background:#000}}#root{{width:{width}px;height:{height}px;position:relative;overflow:hidden;font-family:Arial,sans-serif;color:white}}
#footage{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
#intro{{position:absolute;inset:0;z-index:2;display:flex;align-items:flex-end;padding:{max(24,width//18)}px;box-sizing:border-box;background:linear-gradient(transparent 48%,rgba(0,0,0,.65))}}
#group{{width:100%;overflow:hidden}}#line{{height:{max(3,width//220)}px;width:24%;background:{color};margin-bottom:{max(12,width//90)}px;transform-origin:left}}
#title{{font-size:{max(22,width//22)}px;line-height:1.08;overflow-wrap:anywhere;font-weight:700;letter-spacing:-.025em;margin:0;max-width:95%}}
#subtitle{{font-size:{max(14,width//37)}px;letter-spacing:.08em;text-transform:uppercase;margin:12px 0 0;color:#eee;overflow-wrap:anywhere}}
#brand-logo{{position:absolute;right:6%;top:6%;max-width:23%;max-height:13%;object-fit:contain}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="{width}" data-height="{height}">
<video id="footage" src="./footage.mp4" data-start="0" data-duration="{duration}" data-track-index="0" muted playsinline></video>
<audio id="sound" src="./footage.mp4" data-start="0" data-duration="{duration}" data-track-index="1"></audio>
<section id="intro" class="clip" data-start="0" data-duration="{intro}" data-track-index="2">
{logo_html}<div id="group"><div id="line"></div><h1 id="title">{title}</h1><p id="subtitle">{subtitle}</p></div></section>
</div>
<script>
window.__timelines=window.__timelines||{{}};
const tl=gsap.timeline({{paused:true}});
const style={json.dumps(style)};
const speed=style==="impact"?.30:.65;
tl.fromTo("#line",{{scaleX:0}},{{scaleX:1,duration:speed,ease:"power3.out"}},0);
tl.fromTo("#title",{{y:style==="tech"?-32:36,opacity:0}},{{y:0,opacity:1,duration:speed,ease:"power3.out"}},.12);
tl.fromTo("#subtitle",{{opacity:0,y:10}},{{opacity:1,y:0,duration:.35}},.35);
if(document.querySelector("#brand-logo"))tl.fromTo("#brand-logo",{{opacity:0}},{{opacity:1,duration:.4}},.15);
tl.to("#intro",{{opacity:0,duration:.35,ease:"power2.in"}},Math.max(.75,{intro}-.4));
window.__timelines.main=tl;
</script></body></html>"""

def register(app, root, lock, pid_path, load, change, probe, run, csrf):
    bp = Blueprint("motion_studio", __name__)
    library = root / "_studio"
    brands = library / "brands"
    kits = library / "kits"
    for directory in (brands, kits):
        directory.mkdir(parents=True, exist_ok=True)

    def record(directory, id):
        if not safe_id(id): abort(404)
        p = directory / id / "meta.json"
        if not p.is_file(): abort(404)
        return json.loads(p.read_text(encoding="utf-8"))

    def records(directory):
        return sorted([json.loads(p.read_text(encoding="utf-8"))
                       for p in directory.glob("*/meta.json")],
                      key=lambda item: item.get("created", 0), reverse=True)

    def finish_auto(p, jid, status, note):
        """Final state of an automatic run that was waiting for this motion job (no-op otherwise)."""
        auto=load(p).get("auto_run") or {}
        if auto.get("status")!="awaiting_motion" or auto.get("motion_job")!=jid: return {}
        auto.update(status=status,awaiting_motion=False,motion_note=note,motion_finished=time.time())
        return {"auto_run":auto}

    def job_check(p, jid, allowed=("running",), lease=False):
        item = load(p).get("motion_job", {})
        if not safe_id(jid) or item.get("id") != jid or item.get("status") not in allowed:
            abort(409, "Tarefa inválida ou já encerrada")
        if lease:
            # Fencing: only the worker holding the current, unexpired lease may renew it or publish.
            token = request.headers.get("X-Lease-Token", "")
            if not item.get("lease_token") or not hmac.compare_digest(token, item["lease_token"]):
                abort(409, "Reserva da tarefa inválida")
            if item.get("lease_until", 0) < time.time():
                abort(409, "Reserva da tarefa expirada")
        return item

    def reap_expired():
        """Running jobs whose lease ran out are closed so the slot and the automatic run are released."""
        now = time.time()
        for f in root.glob("*/project.json"):
            p = f.parent
            item = load(p).get("motion_job", {})
            if item.get("status") in ("running", "cancelling") and item.get("lease_until", now + 1) < now:
                item.update(status="expired", error="Reserva expirada sem resultado do worker.")
                change(p, motion_job=item, **finish_auto(p, item["id"], "motion_failed", "Abertura HyperFrames expirou sem resultado."))

    @bp.get("/studio")
    def page():
        return render_template("studio.html", csrf=csrf)

    @bp.get("/api/studio/library")
    def get_library():
        return jsonify({"brands": records(brands), "kits": records(kits), "motions": MOTIONS})

    @bp.post("/api/studio/brands")
    def add_brand():
        name = request.form.get("name", "").strip()[:100]
        subtitle = request.form.get("subtitle", "").strip()[:120]
        if not name: abort(400, "Informe o nome da marca")
        try: color = accent(request.form.get("accent", "#e53945"))
        except ValueError as e: abort(400, str(e))
        bid = uuid.uuid4().hex
        folder = brands / bid
        folder.mkdir()
        logo = request.files.get("logo")
        try:
            has_logo = bool(logo and logo.filename)
            if has_logo:
                source = folder / "input.png"
                data = logo.stream.read(5 * 1024 * 1024 + 1)
                if len(data) > 5 * 1024 * 1024 or data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
                    raise ValueError("Envie um PNG de até 5 MB")
                w = int.from_bytes(data[16:20], "big")
                h = int.from_bytes(data[20:24], "big")
                if not 1 <= w <= 4096 or not 1 <= h <= 4096:
                    raise ValueError("Logo deve ter até 4096 x 4096 pixels")
                source.write_bytes(data)
                run(["ffmpeg","-nostdin","-v","error","-y","-threads","1","-i",str(source),
                     "-frames:v","1","-c:v","png","-threads","1",str(folder/"logo.png")],30)
                source.unlink()
            meta = {"id":bid,"name":name,"subtitle":subtitle,"accent":color,"logo":has_logo,"created":time.time()}
            dump(folder/"meta.json",meta)
        except Exception:
            shutil.rmtree(folder,ignore_errors=True)
            abort(400,"Logo inválido ou não foi possível processar a marca")
        return jsonify(meta),201

    @bp.get("/api/studio/brands/<bid>/logo")
    def brand_logo(bid):
        if not record(brands,bid)["logo"]: abort(404)
        return send_from_directory(brands/bid,"logo.png",mimetype="image/png")

    @bp.post("/api/studio/kits")
    def add_kit():
        upload = request.files.get("kit")
        if not upload or not upload.filename or not upload.filename.lower().endswith(".zip"):
            abort(400,"Envie um arquivo ZIP")
        kid = uuid.uuid4().hex
        folder = kits/kid
        folder.mkdir()
        path = folder/"kit.zip"
        try:
            with path.open("wb") as out:
                remaining = 100*1024*1024
                while True:
                    chunk = upload.stream.read(1024*1024)
                    if not chunk: break
                    remaining -= len(chunk)
                    if remaining < 0: raise ValueError("ZIP acima de 100 MB")
                    out.write(chunk)
            with zipfile.ZipFile(path) as z:
                infos = z.infolist()
                if len(infos)>2000 or sum(i.file_size for i in infos)>500*1024*1024:
                    raise ValueError("ZIP excede os limites de arquivos ou tamanho expandido")
                # Never extract, serve, or execute imported content.
                manifests = [i for i in infos if i.filename.rstrip("/").split("/")[-1]=="manifest.json"
                             and i.file_size <= 65536 and not i.is_dir()]
                manifest = {}
                if manifests:
                    try:
                        with z.open(manifests[0]) as m:
                            manifest=json.loads(m.read(65537))
                        if not isinstance(manifest,dict): manifest={}
                    except (ValueError, RuntimeError, OSError): manifest={}
                preset = None
                if manifest.get("schema") == "cena-motion-v1":
                    try:
                        preset={"accent":accent(manifest.get("accent","#e53945")),
                                "motion":motion(manifest.get("motion","minimal")),
                                "subtitle":str(manifest.get("subtitle",""))[:120]}
                    except ValueError: preset=None
                is_editor=any(i.filename.endswith("/SKILL.md") or i.filename=="SKILL.md" for i in infos) and any(i.filename.endswith("/modelo-projeto/build.py") or i.filename=="modelo-projeto/build.py" for i in infos)
                meta={"id":kid,"package_type":"edit-ia-pro" if is_editor else "design-kit","name":str(manifest.get("name") or Path(upload.filename).name)[:100],
                      "files":len(infos),"entries":[i.filename[:200] for i in infos[:100]],
                      "preset":preset,"created":time.time()}
            dump(folder/"meta.json",meta)
        except (ValueError, OSError, RuntimeError, zipfile.BadZipFile):
            shutil.rmtree(folder,ignore_errors=True)
            abort(400,"ZIP inválido ou acima dos limites")
        return jsonify(meta),201

    @bp.get("/api/studio/kits/<kid>/download")
    def kit_download(kid):
        record(kits,kid)
        return send_from_directory(kits/kid,"kit.zip",as_attachment=True,download_name="design-kit.zip")

    @bp.post("/api/studio/jobs")
    def queue_job():
        data=request.get_json(silent=True) or {}
        if not isinstance(data,dict): abort(400)
        return jsonify(enqueue(data)),202

    def enqueue(data, after_render=False):
        """Queue a HyperFrames opening job. Used by the route and by the automatic pipeline."""
        p=pid_path(str(data.get("project","")))
        source=data.get("source","preview")
        if source not in ("preview","export"): abort(400,"Fonte inválida")
        with lock:
            obj=load(p)
            previous=obj.get("motion_job",{})
            if previous.get("status") in ("preparing","queued","finalizing") or (previous.get("status") in ("running","cancelling") and time.time()<previous.get("lease_until",previous.get("heartbeat",previous.get("claimed",0))+LEASE)):
                abort(409,"Já existe uma tarefa Motion neste projeto")
            if obj["status"] in ("queued","analyzing","rendering") and not after_render: abort(409,"Aguarde o FFmpeg")
            base=p/(source+".mp4")
            if not obj.get(source+"_available") or not base.is_file():
                abort(400,"Gere primeiro a prévia ou exportação FFmpeg")
            if obj.get(source+"_overlay", obj.get("overlay")) and not after_render:
                # The base carries FFmpeg's basic title: re-render it without the title first, then queue this
                # opening automatically (one owner for the opening, no duplicate title).
                pending={k:v for k,v in data.items() if k in ("project","source","title","subtitle","motion","accent","brand","kit")}
                change(p,overlay=False,pending_motion=pending,status="queued",progress=0,error="")
                app.extensions["cena_tasks"].put((p,source))
                return {"status":"waiting_base","message":"Renderizando a base sem o título básico; a abertura entra na fila em seguida."}
            title=str(data.get("title") or obj["name"])[:100]
            subtitle=str(data.get("subtitle") or "")[:120]
            try:
                style=motion(data.get("motion","minimal")); color=accent(data.get("accent","#e53945"))
            except ValueError as e: abort(400,str(e))
            logo=None
            if data.get("brand"):
                brand=record(brands,data["brand"])
                color=brand["accent"]; subtitle=subtitle or brand["subtitle"]
                if brand["logo"]: logo=brands/brand["id"]/"logo.png"
            if data.get("kit"):
                kit=record(kits,data["kit"])
                if not kit.get("preset"): abort(400,"Kit arquivado; manifesto não compatível com presets")
                style=kit["preset"]["motion"]; color=kit["preset"]["accent"]
                subtitle=subtitle or kit["preset"]["subtitle"]
            jid=uuid.uuid4().hex; folder=p/"motion"/jid; folder.mkdir(parents=True)
            try:
                # Snapshot of the full video by hard link (later replacement of the base does not affect this job);
                # HyperFrames only receives the opening window.
                os.link(base,folder/"base.mp4")
                meta=probe(folder/"base.mp4")
                window=round(min(meta["duration"],OPENING_WINDOW),3)
                if logo: shutil.copyfile(logo,folder/"logo.png")
                (folder/"index.html").write_text(composition(meta["width"],meta["height"],window,
                    title,subtitle,color,style,bool(logo)),encoding="utf-8")
                job={"id":jid,"status":"preparing","source":source,"style":style,"title":title,
                     "width":meta["width"],"height":meta["height"],"duration":window,"full_duration":meta["duration"],
                     "created":time.time(),
                     # Frames of the frozen base, from the manifest published with it (the Reviewer requires them).
                     "base_frames":(load(p).get("manifest_"+source) or {}).get("frames")}
                change(p,motion_job=job)
                if after_render:
                    prepare(p,jid)  # already inside the FFmpeg worker (automatic run / pending base)
                else:
                    app.extensions["cena_tasks"].put((p,"motion-prep:"+jid))
            except Exception:
                shutil.rmtree(folder,ignore_errors=True); raise
        return job

    app.extensions["cena_motion_enqueue"]=enqueue

    def prepare(p, jid):
        """FFmpeg work: cut the opening window that HyperFrames will animate, then make the job claimable."""
        item=load(p).get("motion_job",{})
        if item.get("id")!=jid or item.get("status")!="preparing": return
        folder=p/"motion"/jid
        try:
            run(["ffmpeg","-nostdin","-v","error","-y","-threads","1","-i",str(folder/"base.mp4"),"-t",str(item["duration"]),
                 "-c:v","libx264","-preset","veryfast","-crf","16","-pix_fmt","yuv420p","-r","30",
                 "-c:a","aac","-ar","48000","-ac","2","-threads","1",str(folder/"footage.mp4")],120)
        except Exception as e:
            import executor
            with lock:
                item=load(p).get("motion_job",{})
                if item.get("id")==jid and item.get("status")=="preparing":
                    if executor.cancelled(): item.update(status="cancelled",note="Preparação da abertura cancelada.")
                    else: item.update(status="error",error="Falha ao preparar a abertura: "+str(e)[-300:])
                    change(p,motion_job=item,**finish_auto(p,jid,"partial" if executor.cancelled() else "motion_failed",
                                                          "Abertura HyperFrames não preparada."))
            raise
        with lock:
            item=load(p).get("motion_job",{})
            if item.get("id")==jid and item.get("status")=="preparing":
                item.update(status="queued"); change(p,motion_job=item)

    app.extensions["cena_motion_prepare"]=prepare

    def finalize(p, jid, threads="2"):
        """FFmpeg queue task: opening (HyperFrames) + rest of the snapshot → final.mp4, Reviewer, delivery manifest."""
        from auto import qc
        with lock:
            item=load(p).get("motion_job",{})
            if item.get("id")!=jid or item.get("status")!="finalizing": return
        folder=p/"motion"/jid; out=folder/"final.tmp.mp4"
        w,h=item["width"],item["height"]; window=item["duration"]; full=item.get("full_duration",window)
        fast=item["source"]=="preview"
        enc=["-c:v","libx264","-preset","ultrafast" if fast else "veryfast","-crf","24" if fast else "19","-pix_fmt","yuv420p",
             "-threads",threads,"-c:a","aac","-ar","48000","-ac","2","-movflags","+faststart"]
        norm_v=f"fps=30,scale={w}:{h},setsar=1,format=yuv420p"; norm_a="aresample=48000,aformat=channel_layouts=stereo"
        change(p,status="rendering",progress=90)
        try:
            _join(p,jid,item,folder,out,window,full,w,h,enc,norm_v,norm_a,threads)
            _publish(p,jid,out,folder,full,w,h)
        except Exception as e:
            import executor
            if executor.cancelled(): raise
            with lock:
                item=load(p).get("motion_job",{})
                if item.get("id")==jid:
                    item.update(status="error",error="Falha ao juntar a abertura: "+str(e)[-300:])
                    change(p,motion_job=item,**finish_auto(p,jid,"motion_failed","Falha ao juntar a abertura ao vídeo."))
            raise

    def _join(p,jid,item,folder,out,window,full,w,h,enc,norm_v,norm_a,threads):
        if full-window>0.1:
            run(["ffmpeg","-nostdin","-v","error","-y","-filter_complex_threads",threads,"-i",str(folder/"motion.mp4"),
                 "-ss",str(window),"-i",str(folder/"base.mp4"),"-filter_complex",
                 f"[0:v]{norm_v}[v0];[1:v]{norm_v}[v1];[0:a]{norm_a}[a0];[1:a]{norm_a}[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
                 "-map","[v]","-map","[a]",*enc,str(out)],3600)
        else:
            run(["ffmpeg","-nostdin","-v","error","-y","-i",str(folder/"motion.mp4"),"-vf",norm_v,"-af",norm_a,*enc,str(out)],3600)

    def _publish(p,jid,out,folder,full,w,h):
        from auto import qc
        # The joined file keeps exactly the frames of the frozen base it was made from (same edit, new opening):
        # recorded with the snapshot; counted on the base for older jobs; unknown blocks publication.
        job=load(p).get("motion_job") or {}
        base_frames=job.get("base_frames") if job.get("id")==jid else None
        if not base_frames:
            try:
                base_frames=int(json.loads(run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries",
                                                 "stream=nb_read_frames","-of","json",str(folder/"base.mp4")],900))["streams"][0]["nb_read_frames"])
            except Exception:
                base_frames=None
        if base_frames:
            ok,findings=qc(out,full,(w,h),None,base_frames)
        else:
            ok,findings=False,["Falha: não foi possível determinar a quantidade de quadros esperada; resultado não publicado."]
        import executor
        with executor.promoting(), lock:  # never publish after a cancel; ordered against request_cancel
            obj=load(p); item=obj.get("motion_job",{})
            if item.get("id")!=jid: out.unlink(missing_ok=True); return
            state={"status":"preview_ready" if item["source"]=="preview" else "ready","progress":100}
            if not obj.get(item["source"]+"_available"): state={"status":"planned","progress":100}
            current=p/(item["source"]+".mp4")
            stale=not (current.is_file() and os.path.samefile(current,folder/"base.mp4"))
            if ok and stale:
                # The FFmpeg version changed while the opening was being made: keep the result, publish nothing.
                out.replace(folder/"final.mp4")
                item.update(status="ready",finished=time.time(),qc=findings,stale=True)
                change(p,motion_job=item,**state,
                       **finish_auto(p,jid,"partial","Abertura concluída sobre uma versão anterior do vídeo; não publicada."))
            elif ok:
                out.replace(folder/"final.mp4")
                item.update(status="ready",finished=time.time(),qc=findings)
                deliverable=dict(obj.get("deliverable") or {})
                import hashlib
                deliverable[item["source"]]={"source":"hyperframes","artifact":f"motion/{jid}/final.mp4","job":jid,
                                             "run_id":(obj.get("auto_run") or {}).get("id"),
                                             "plan_sha":hashlib.sha256(json.dumps(obj.get("plan"),sort_keys=True).encode()).hexdigest()[:16],
                                             "qc_passed":True,"qc":findings,"at":time.time()}
                change(p,motion_job=item,deliverable=deliverable,**state,
                       **finish_auto(p,jid,"done","Vídeo final com abertura HyperFrames aprovado e publicado."))
            else:
                out.replace(folder/"final-rejected.mp4")
                item.update(status="rejected",finished=time.time(),qc=findings)
                change(p,motion_job=item,**state,
                       **finish_auto(p,jid,"partial","Vídeo final com HyperFrames reprovado no controle de qualidade: "+" ".join(findings)[:200]))

    app.extensions["cena_motion_finalize"]=finalize
    app.extensions["cena_brand"]=lambda bid: record(brands,bid)
    app.extensions["cena_brand_logo"]=lambda bid: brands/bid/"logo.png"

    @bp.get("/api/studio/worker")
    def worker_info():
        from version import VERSION
        return jsonify({"csrf":app.config.get("CSRF_TOKEN",csrf),"version":VERSION})

    @bp.post("/api/studio/claim")
    def claim():
        beat()
        def take():
            with lock:
                reap_expired()
                candidates=[]
                for p in root.iterdir():
                    if not (p/"project.json").is_file(): continue
                    item=load(p).get("motion_job",{})
                    if item.get("status")=="queued":
                        candidates.append((item["created"],p,item))
                if not candidates: return None
                _,p,item=min(candidates,key=lambda entry:entry[0])
                now=time.time()
                item.update(status="running",claimed=now,heartbeat=now,lease_until=now+LEASE,lease_token=uuid.uuid4().hex)
                change(p,motion_job=item)
                return {**item,"project":p.name}
        from gate import try_claim_motion
        job=try_claim_motion(root,app.extensions.get("cena_ffmpeg_queue",lambda:0),take)
        if not job: return ("",204)  # slot busy or nothing queued; the worker retries in a few seconds
        return jsonify(job)

    def beat(job=None):
        try:
            tmp=library/("worker-heartbeat.%s.tmp"%uuid.uuid4().hex)
            tmp.write_text(json.dumps({"at":time.time(),"job":job}),encoding="utf-8"); tmp.replace(library/"worker-heartbeat.json")
        except OSError: pass

    @bp.post("/api/studio/jobs/<pid>/<jid>/heartbeat")
    def job_heartbeat(pid,jid):
        p=pid_path(pid)
        with lock:
            item=job_check(p,jid,lease=True)
            now=time.time(); item.update(heartbeat=now,lease_until=now+LEASE); change(p,motion_job=item)
        beat(jid)
        return ("",204)

    @bp.post("/api/studio/jobs/<pid>/<jid>/cancel")
    def cancel(pid,jid):
        p=pid_path(pid)
        with lock:
            item=job_check(p,jid,("preparing","queued","running"))
            if item["status"]=="running":
                # Publishing is revoked now, but the CPU stays reserved until the worker confirms it stopped
                # (P0-03): heartbeats are refused, the worker kills the render and reports, then → cancelled.
                item.update(status="cancelling",cancel_requested=time.time())
                change(p,motion_job=item)
            else:
                item.update(status="cancelled",lease_token="",lease_until=0)
                change(p,motion_job=item,**finish_auto(p,jid,"partial","Abertura HyperFrames cancelada; vídeo FFmpeg aprovado permanece."))
        return jsonify(item)

    @bp.get("/api/studio/jobs/<pid>/<jid>/bundle")
    def bundle(pid,jid):
        p=pid_path(pid)
        with lock:
            if request.headers.get("Authorization","").startswith("Bearer "):
                job_check(p,jid,("running",),lease=True)  # the worker credential only reaches its reserved job
            else:
                job_check(p,jid,("queued","running","ready","error","cancelled","finalizing","rejected"))
        folder=p/"motion"/jid
        # Archive contains only app-generated HTML and normalized project media.
        temp=tempfile.TemporaryFile(mode="w+b")
        try:
            with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_STORED) as z:
                for name in ("index.html","footage.mp4","logo.png"):
                    if (folder/name).is_file(): z.write(folder/name,name)
                z.writestr("README.txt","Copy local gsap.min.js next to index.html (GSAP 3.14.2), then run hyperframes render . --output motion.mp4 --fps 30 --workers 1.\n")
            temp.seek(0)
            return send_file(temp,mimetype="application/zip",as_attachment=True,download_name="hyperframes-project.zip")
        except Exception:
            temp.close(); raise

    @bp.post("/api/studio/jobs/<pid>/<jid>/result")
    def result(pid,jid):
        p=pid_path(pid)
        with lock: job_check(p,jid,lease=True)
        folder=p/"motion"/jid
        if not request.content_length or request.content_length > 2*1024**3:
            abort(413,"Resultado acima de 2 GB ou tamanho desconhecido")
        temp=folder/(uuid.uuid4().hex+".upload")
        try:
            with temp.open("wb") as out: shutil.copyfileobj(request.stream,out,length=1024*1024)
            meta=probe(temp)
            with lock:
                item=job_check(p,jid,lease=True)
                if abs(meta["duration"]-item["duration"])>1.0 or (meta["width"],meta["height"])!=(item["width"],item["height"]):
                    abort(400,"Resultado com duração ou resolução incompatível")
                if not meta["audio"]: abort(400,"Resultado sem faixa de áudio")
            # Full decode check outside the lock: a truncated or corrupt file is rejected.
            try: run(["ffmpeg","-nostdin","-v","error","-xerror","-threads","1","-i",str(temp),"-f","null","-"],900)
            except Exception: abort(400,"Resultado corrompido ou não decodificável")
            with lock:
                item=job_check(p,jid,lease=True)
                temp.replace(folder/"motion.mp4")
                item.update(status="finalizing",delivered=time.time())
                change(p,motion_job=item)
                # Joining the opening with the rest of the video is FFmpeg work: it goes through the render queue.
                app.extensions["cena_tasks"].put((p,"motion:"+jid))
        finally:
            temp.unlink(missing_ok=True)
        return jsonify(item)

    @bp.post("/api/studio/jobs/<pid>/<jid>/error")
    def fail(pid,jid):
        p=pid_path(pid)
        with lock:
            item=job_check(p,jid,("running","cancelling"),lease=True)
            if item["status"]=="cancelling":
                # Worker confirmed it stopped: release the reservation.
                item.update(status="cancelled",lease_token="",lease_until=0,stopped=time.time())
                change(p,motion_job=item,**finish_auto(p,jid,"partial","Abertura HyperFrames cancelada; vídeo FFmpeg aprovado permanece."))
                return jsonify(item)
            item.update(status="error",error=str((request.get_json(silent=True) or {}).get("error","Falha do worker"))[-1200:])
            change(p,motion_job=item,**finish_auto(p,jid,"motion_failed","Falha na abertura HyperFrames: "+item["error"][:240]))
        return jsonify(item)

    @bp.get("/api/studio/jobs/<pid>/<jid>/video")
    def video(pid,jid):
        p=pid_path(pid)
        with lock: job_check(p,jid,("ready","finalizing","rejected"))
        name="final.mp4" if (p/"motion"/jid/"final.mp4").is_file() else "motion.mp4"
        return send_from_directory(p/"motion"/jid,name,conditional=True)

    app.register_blueprint(bp)
