"""Original CENA creative workflow. No third-party commercial code is embedded."""
import io
import json
import os
import re
import time
import uuid
import zipfile
from pathlib import Path
from flask import Blueprint, abort, jsonify, render_template, request, send_file, send_from_directory
from intelligence import ai_settings

BUSY={"queued","analyzing","rendering"}

def ai_config_status():
    missing=[k for k in ("AI_BASE_URL","AI_MODEL") if not os.getenv(k,"").strip()]
    if missing: return "Configure "+", ".join(missing)+"."
    return "Confira URL, modelo, credenciais e conectividade do provedor."

def create_storyboard(p, project, plan, run, change):
    # Sample one representative image from the midpoint of each planned cut.
    # This is a visual review aid, not semantic video analysis.
    revision=uuid.uuid4().hex
    folder=p/"storyboards"/revision
    folder.mkdir(parents=True)
    rows=[]
    timeline=0
    cuts=plan["cortes"]
    change(p,status="analyzing",progress=20)
    for i,c in enumerate(cuts):
        name=f"{i:03d}.jpg"
        offset=c["inicio"]+c["duracao"]/2
        try:
            run(["ffmpeg","-nostdin","-v","error","-y","-threads","1","-ss",str(offset),
                 "-i",str(p/"originals"/c["arquivo"]),"-frames:v","1",
                 "-vf","scale=320:320:force_original_aspect_ratio=decrease",
                 "-threads","1","-q:v","5",str(folder/name)],30)
            frame=name if (folder/name).is_file() else None
        except Exception:
            frame=None
        rows.append({"index":i,"frame":frame,"at":round(timeline,3),"sample_at":round(offset,3)})
        timeline+=c["duracao"]
        change(p,progress=20+int(75*(i+1)/len(cuts)))
    change(p,status="planned",progress=100,storyboard=rows,storyboard_id=revision)

def register(app, root, lock, pid_path, load, change, validate_plan, probe, csrf):
    bp=Blueprint("creative",__name__)

    @bp.get("/creative")
    def page():
        return render_template("creative.html",csrf=csrf)

    @bp.get("/api/creative/config")
    def config():
        return jsonify({"configured":bool(os.getenv("AI_BASE_URL") and ai_settings(root)["director"]),
                        "has_key":bool(os.getenv("AI_API_KEY")),"model":ai_settings(root)["director"],
                        "hint":ai_config_status()})

    @bp.get("/api/creative/<pid>")
    def project(pid):
        p=pid_path(pid)
        obj=load(p)
        return jsonify(obj)

    @bp.post("/api/creative/<pid>/revise")
    def revise(pid):
        p=pid_path(pid)
        data=request.get_json(silent=True)
        if not isinstance(data,dict) or not isinstance(data.get("cortes"),list):
            abort(400,"Plano inválido")
        with lock:
            obj=load(p)
            if obj["status"] in BUSY: abort(409,"Aguarde o processamento")
            if not obj.get("plan"): abort(400,"Gere um roteiro primeiro")
            if data.get("base")!=obj.get("plan"): abort(409,"O plano mudou; recarregue o projeto")
            if not 1<=len(data["cortes"])<=120: abort(400,"Use de 1 a 120 cortes")
            media=obj.get("media_info")
            if not media:
                try:
                    media=[{**m,**probe(p/"originals"/m["id"])}
                           for m in obj["media"] if m["kind"]=="video"]
                except Exception: abort(400,"Não foi possível ler as mídias")
            try:
                incoming={"titulo":str(data.get("titulo",""))[:120],
                          "roteiro":str(data.get("roteiro",""))[:10000],
                          "cortes":data["cortes"]}
                plan=validate_plan(incoming,media,obj["duration"])
                if len(plan["cortes"])!=len(data["cortes"]):
                    abort(400,"Cortes inválidos ou duração acima do limite")
                for old,new in zip(data["cortes"],plan["cortes"]):
                    if abs(float(old["duracao"])-new["duracao"])>.01:
                        abort(400,"Duração excede o clipe ou limite do projeto")
            except (ValueError,TypeError,KeyError,AttributeError):
                abort(400,"Tempos ou dados inválidos")
            history=p/"plan-history"
            history.mkdir(exist_ok=True)
            (history/(uuid.uuid4().hex+".json")).write_text(json.dumps(obj["plan"],ensure_ascii=False,indent=2),encoding="utf-8")
            change(p,plan=plan,plan_source="revisado",media_info=media,storyboard=[],
                   storyboard_id="",preview_available=False,export_available=False,
                   status="planned",progress=100,warning="",error="",
                   revision_count=int(obj.get("revision_count",0))+1)
        return jsonify(load(p))

    @bp.get("/api/creative/<pid>/frame/<revision>/<name>")
    def frame(pid,revision,name):
        p=pid_path(pid)
        if not re.fullmatch(r"[0-9a-f]{32}",revision) or not re.fullmatch(r"[0-9]{3}\.jpg",name):
            abort(404)
        return send_from_directory(p/"storyboards"/revision,name,mimetype="image/jpeg")

    @bp.get("/api/creative/<pid>/handoff")
    def handoff(pid):
        p=pid_path(pid)
        obj=load(p)
        plan=obj.get("plan")
        if not plan: abort(400,"Gere o roteiro primeiro")
        names={m["id"]:m["name"] for m in obj["media"]}
        lines=["# Briefing CENA Studio AI","",f"Projeto: {obj['name']}",
               f"Formato: {obj['format']} | Estilo: {obj['style']} | Cor: {obj['look']}",
               f"Tema: {obj.get('theme','')}","",obj.get("prompt",""),"",
               "## Roteiro",plan["roteiro"],"","## Plano de cortes",""]
        t=0
        for c in plan["cortes"]:
            lines.append(f"- Timeline {t:.2f}s | {names.get(c['arquivo'],c['arquivo'])} | origem {c['inicio']:.2f}s | duração {c['duracao']:.2f}s")
            if c.get("intencao"): lines.append("  Intenção: "+c["intencao"])
            if c.get("texto"): lines.append("  Sugestão de texto: "+c["texto"])
            t+=c["duracao"]
        lines.extend(["","## Instruções de edição externa",
                      "Use somente material autorizado. Preserve os originais. Confirme o conteúdo real das cenas e a identidade visual.",
                      "Se houver fala, transcreva e valide os tempos de palavras antes de inserir legendas.",
                      "Se for aftermovie, mantenha ambiente, música e ritmo visual. Não remova silêncio indiscriminadamente.",
                      "As sugestões de texto não são legendas verificadas. Não invente números, depoimentos ou especificações.",
                      "Revise um trecho curto antes da exportação completa.",
                      "O EDIT IA PRO pode ser usado separadamente por quem possui licença. Este ZIP não contém seu código, fontes, sons ou vídeos."])
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("briefing.md","\n".join(lines))
            z.writestr("plano-cena.json",json.dumps(plan,ensure_ascii=False,indent=2))
            z.writestr("midias.json",json.dumps(obj["media"],ensure_ascii=False,indent=2))
        buffer.seek(0)
        return send_file(buffer,mimetype="application/zip",as_attachment=True,download_name="cena-briefing.zip")

    app.register_blueprint(bp)
