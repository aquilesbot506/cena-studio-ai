"""Scoped credential for the PRO editor worker; independent of the existing motion worker."""
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

PATHS = re.compile(r"^/api/pro/worker/(claim|jobs/[0-9a-f-]{36}/[0-9a-f]{32}/(bundle|result|error|progress|sample))$")


def token_file(root):
    return Path(root) / "_studio" / "pro-worker.sha256"


def issue(root):
    path = token_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    temp = path.with_name(path.name + "." + secrets.token_hex(8))
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(hashlib.sha256(token.encode()).hexdigest())
    temp.replace(path)
    return token


def valid(root, token):
    try:
        digest = token_file(root).read_text().strip()
    except OSError:
        return False
    return bool(token) and hmac.compare_digest(digest, hashlib.sha256(token.encode()).hexdigest())


if __name__ == "__main__":
    print(issue(os.environ.get("DATA_DIR", "/data")))
