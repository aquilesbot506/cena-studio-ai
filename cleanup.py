"""Retention: remove only files the Studio generated that nothing references any more.

Never touches originals, the current plan, the current preview/export, the current storyboard, the current
motion job, any artifact referenced by the delivery manifest, plan history or imported kits/brands.
Rejected candidates are kept for 7 days for diagnosis. Busy projects are skipped entirely.
"""
import json
import shutil
import time

BUSY = {"queued", "analyzing", "rendering"}
CANDIDATE_TTL = 7 * 86400


def _size(path):
    if path.is_file(): return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def plan(root):
    """List what can be removed: [(path, bytes, reason)]."""
    out, now = [], time.time()
    for f in root.glob("*/project.json"):
        p = f.parent
        try: obj = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
        if obj.get("status") in BUSY: continue
        keep_jobs = {(obj.get("motion_job") or {}).get("id")}
        keep_jobs |= {d.get("job") for d in (obj.get("deliverable") or {}).values()}
        for d in (p / "motion").glob("*"):
            if d.is_dir() and d.name not in keep_jobs:
                out.append((d, _size(d), "abertura Motion antiga sem referência"))
        current_sb = obj.get("storyboard_id")
        for d in (p / "storyboards").glob("*"):
            if d.is_dir() and d.name != current_sb:
                out.append((d, _size(d), "storyboard de versão anterior"))
        for d in p.glob("work-*"):
            if d.is_dir(): out.append((d, _size(d), "temporário de renderização interrompida"))
        for c in p.glob("*-candidate.mp4"):
            kind = c.name.split("-candidate")[0]
            if not obj.get(kind + "_candidate") or now - c.stat().st_mtime > CANDIDATE_TTL:
                out.append((c, _size(c), "vídeo reprovado/candidato expirado"))
    return out


def run(root):
    removed, freed = 0, 0
    for path, size, _ in plan(root):
        try:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
            removed += 1; freed += size
            if path.name.endswith("-candidate.mp4"):
                # Keep project flags truthful: the rejected video is gone.
                f = path.parent / "project.json"
                obj = json.loads(f.read_text(encoding="utf-8"))
                obj[path.name.split("-candidate")[0] + "_candidate"] = False
                tmp = path.parent / "project.tmp"; tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"); tmp.replace(f)
        except (OSError, ValueError):
            pass
    return removed, freed
