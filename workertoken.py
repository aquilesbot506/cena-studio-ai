"""Exclusive worker credential: a random bearer token, stored only as a SHA-256 hash in the data volume.

It authorizes the HyperFrames worker endpoints and nothing else (no dashboard, no projects API).
Generate on the server so the token never appears on screen:
    docker compose exec -T studio python workertoken.py | sed 's/^/CENA_STUDIO_WORKER_TOKEN=/' > ~/.config/cena-studio/worker.env
Generating a new token revokes the previous one.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path

WORKER_PATHS = re.compile(r"^/api/studio/(worker|claim|jobs/[0-9a-f-]{36}/[0-9a-f]{32}/(bundle|heartbeat|result|error))$")


def _file(root):
    return Path(root) / "_studio" / "worker-token.json"


def issue(root):
    token = secrets.token_urlsafe(32)
    f = _file(root); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"sha256": hashlib.sha256(token.encode()).hexdigest()}), encoding="utf-8")
    os.chmod(tmp, 0o600); tmp.replace(f)
    return token


def valid(root, token):
    try: stored = json.loads(_file(root).read_text(encoding="utf-8"))["sha256"]
    except (OSError, ValueError, KeyError): return False
    return bool(token) and hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), stored)


def configured(root):
    return _file(root).is_file()


if __name__ == "__main__":
    print(issue(os.environ.get("DATA_DIR", "/data")))
