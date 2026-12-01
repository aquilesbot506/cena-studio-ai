"""Render gate: one exclusive owner of the render CPU at a time — "ffmpeg" (in-container queue) or "motion"
(HyperFrames worker). The CPU is shared with other CENA services, so heavy jobs are strictly serialized.

- The FFmpeg worker announces that it is waiting *before* checking, so no motion job can be claimed in
  between (fixes the TASKS.get()/BUSY.set() window), then acquires ownership atomically.
- A motion claim is decided under the same lock: refused while FFmpeg owns, waits or has queued work, and
  while another motion job is still within its lease (so two workers never render at once).
- The motion lease (MOTION_LEASE) is longer than the worker's subprocess timeout (60 min), so an expired lease
  really means the job is gone, not that it is still rendering.
"""
import json
import threading
import time

LOCK = threading.RLock()
MOTION_LEASE = 65 * 60          # > worker subprocess timeout (3600 s)
_state = {"owner": None, "since": 0.0, "ffmpeg_waiting": False}


def state():
    with LOCK:
        return dict(_state)


def motion_running(root):
    now = time.time()
    for f in root.glob("*/project.json"):
        try: job = json.loads(f.read_text(encoding="utf-8")).get("motion_job", {})
        except (OSError, ValueError): continue
        until = job.get("lease_until", job.get("heartbeat", job.get("claimed", 0)) + MOTION_LEASE)
        if job.get("status") in ("running", "cancelling") and now < until:
            return True
    for f in root.glob("*/pro-job.json"):
        try: job = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
        if job.get("status") == "running" and now < job.get("lease_until",0):
            return True
    return False


def acquire_ffmpeg(root, on_wait=None, poll=5):
    """Block until FFmpeg owns the render slot. Returns seconds waited."""
    start = time.time()
    with LOCK: _state["ffmpeg_waiting"] = True
    try:
        while True:
            with LOCK:
                if _state["owner"] is None and not motion_running(root):
                    _state.update(owner="ffmpeg", since=time.time())
                    return time.time() - start
            if on_wait: on_wait()
            time.sleep(poll)
    finally:
        with LOCK: _state["ffmpeg_waiting"] = False


def release_ffmpeg():
    with LOCK:
        if _state["owner"] == "ffmpeg": _state.update(owner=None, since=0.0)


def ffmpeg_active():
    with LOCK:
        return _state["owner"] == "ffmpeg" or _state["ffmpeg_waiting"]


def try_maintenance(root, queued_ffmpeg, work):
    """Run `work()` holding the render slot exclusively (no FFmpeg, no HyperFrames, nothing queued).
    Returns (True, result) or (False, None) when busy."""
    with LOCK:
        if _state["owner"] or _state["ffmpeg_waiting"] or queued_ffmpeg() or motion_running(root):
            return False, None
        _state.update(owner="maintenance", since=time.time())
    try:
        return True, work()
    finally:
        with LOCK: _state.update(owner=None, since=0.0)


def try_claim_motion(root, queued_ffmpeg, claim):
    """Run `claim()` only if the render slot is free. Returns claim()'s result, or None when refused."""
    with LOCK:
        if _state["owner"] or _state["ffmpeg_waiting"] or queued_ffmpeg() or motion_running(root):
            return None
        return claim()
