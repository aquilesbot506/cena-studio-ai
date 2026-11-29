"""Render gate: FFmpeg (in-container queue) and the HyperFrames worker never render at the same time.

The CPU is shared with other CENA services, so heavy jobs are strictly serialized:
- the motion worker gets no job while FFmpeg is busy or has queued work;
- FFmpeg waits while a motion job is running (bounded wait, so an abandoned job cannot block forever).
"""
import json
import threading
import time

FFMPEG_BUSY = threading.Event()
MOTION_WAIT_MAX = 45 * 60  # seconds a fresh motion job may hold the CPU before FFmpeg proceeds anyway


def motion_running(root):
    now = time.time()
    for f in root.glob("*/project.json"):
        try: job = json.loads(f.read_text(encoding="utf-8")).get("motion_job", {})
        except (OSError, ValueError): continue
        if job.get("status") == "running" and now - job.get("claimed", 0) < MOTION_WAIT_MAX:
            return True
    return False


def wait_for_motion(root, on_wait=None, poll=5):
    """Block the FFmpeg worker while a HyperFrames render is in progress. Returns seconds waited."""
    start = time.time()
    while motion_running(root):
        if on_wait: on_wait()
        time.sleep(poll)
    return time.time() - start
