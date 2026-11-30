"""Isolated PRO smoke test. Run in the Studio image via python - < tests/pro_test.py."""
import io
import json
import tempfile
import uuid
import zipfile
from pathlib import Path
from flask import Flask, abort, request
from pro_editor import register
from pro_worker_token import PATHS, issue, valid

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    pid = str(uuid.uuid4())
    p = root / pid
    (p/"originals").mkdir(parents=True)
    mid = uuid.uuid4().hex+".mp4"
    (p/"originals"/mid).write_bytes(b"test-media")
    obj = {"id":pid, "name":"Test", "format":"9:16", "duration":10, "media":[{"id":mid,"name":"test.mp4","kind":"video"}]}
    (p/"project.json").write_text(json.dumps(obj))
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1024*1024
    token = issue(root)
    assert valid(root,token) and not valid(root,token+"x")
    assert not PATHS.fullmatch("/api/projects")
    @app.before_request
    def auth():
        if request.path.startswith("/api/pro/worker/"):
            if not PATHS.fullmatch(request.path) or not valid(root,request.headers.get("Authorization","").removeprefix("Bearer ")):
                abort(403)
    def pid_path(value):
        if value != pid:
            abort(404)
        return p
    def probe(path):
        if path.read_bytes() != b"candidate":
            raise ValueError()
        return {"width":1080,"height":1920,"duration":10,"audio":True}
    register(app,root,pid_path,lambda _:obj,probe,"csrf")
    c = app.test_client()
    result = c.get("/api/pro/"+pid+"/bundle")
    assert result.status_code == 200
    with zipfile.ZipFile(io.BytesIO(result.data)) as z:
        assert z.read("originals/"+mid)==b"test-media"
        assert "BRIEFING.md" in z.namelist()
    result.close()
    assert c.post("/api/pro/"+pid+"/queue",json={}).status_code==400
    job = c.post("/api/pro/"+pid+"/queue",json={"authorize":True}).json
    assert job["status"]=="queued"
    assert c.post("/api/pro/"+pid+"/queue",json={"authorize":True}).status_code==409
    assert c.post("/api/pro/worker/claim").status_code==403
    headers={"Authorization":"Bearer "+token}
    claimed=c.post("/api/pro/worker/claim",headers=headers).json["job"]
    assert claimed["id"]==job["id"] and claimed["project"]==pid
    assert c.post("/api/pro/worker/claim",headers=headers).json["job"] is None
    base="/api/pro/worker/jobs/"+pid+"/"+job["id"]
    result=c.get(base+"/bundle",headers=headers)
    assert result.status_code==200
    result.close()
    assert c.post(base+"/result",headers=headers,data=b"invalid").status_code==400
    result=c.post(base+"/result",headers=headers,data=b"candidate")
    assert result.status_code==201, result.data
    version=result.json["version"]
    assert (p/"pro"/(version+".mp4")).read_bytes()==b"candidate"
    assert c.post(base+"/result",headers=headers,data=b"candidate").status_code==409
    assert not (p/"export.mp4").exists()
    assert c.get("/api/pro/"+pid+"/video/"+version).status_code==200
    print("PRO smoke: OK (mock media probe; real Claude and codecs not tested)")
