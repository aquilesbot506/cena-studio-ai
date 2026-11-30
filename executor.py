"""Cancellable subprocess executor for the render worker thread.

Every FFmpeg/ffprobe call made while processing a task (rendering, Vision frame extraction, Reviewer, joining
the HyperFrames opening) goes through `run()`/`run_capture()`, so cancelling a task stops whatever is running
and no stage can complete after a cancel. State is protected by a lock.
"""
import subprocess
import threading

_LOCK = threading.Lock()
_STATE = {"project": None, "proc": None, "cancel": False}
WORKER_THREAD = "render-worker"


class Cancelled(RuntimeError):
    pass


def _mine():
    return threading.current_thread().name == WORKER_THREAD


def begin(project):
    with _LOCK: _STATE.update(project=project, proc=None, cancel=False)


def end():
    with _LOCK: _STATE.update(project=None, proc=None, cancel=False)


def current_project():
    with _LOCK: return _STATE["project"]


def cancelled():
    with _LOCK: return _STATE["cancel"]


def check():
    """Raise Cancelled if the current task was cancelled (call between stages and before publishing)."""
    if _mine() and cancelled(): raise Cancelled("Cancelado pelo usuário")


def request_cancel(project):
    """Cancel the running task of `project`. Returns True if it was the running task."""
    with _LOCK:
        if _STATE["project"] != project: return False
        _STATE["cancel"] = True
        proc = _STATE["proc"]
    if proc and proc.poll() is None: proc.terminate()
    return True


def run_capture(args, timeout=1800):
    """Run a command; returns (returncode, stdout, stderr). Cancellable when called from the render worker."""
    check()
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    mine = _mine()
    if mine:
        with _LOCK: _STATE["proc"] = proc
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.communicate()
        raise RuntimeError("Tempo limite do FFmpeg excedido")
    finally:
        if mine:
            with _LOCK: _STATE["proc"] = None
    check()
    return proc.returncode, out, err


def run(args, timeout=1800):
    code, out, err = run_capture(args, timeout)
    if code: raise RuntimeError(err.decode(errors="replace")[-1600:])
    return out
