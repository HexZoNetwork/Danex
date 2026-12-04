import hashlib
import hmac
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict

import docker
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="HexAI Sandbox Runner", version="1.0.0", docs_url=None, redoc_url=None)

SECRET = os.environ.get("SANDBOX_SHARED_SECRET", "")
DATA_ROOT = Path(os.environ.get("SANDBOX_DATA_ROOT", "/data")).resolve()
HOST_DATA = Path(os.environ.get("SANDBOX_HOST_DATA", "/opt/hexai/data")).resolve()
IMAGE = os.environ.get("SANDBOX_IMAGE", "python:3.12-slim")
USER_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
MAX_OUTPUT = 200000

client = docker.from_env()


class RunBody(BaseModel):
    user: str = Field(min_length=1, max_length=64)
    language: str = Field(default="shell", max_length=16)
    code: str = Field(min_length=1, max_length=60000)
    timeout: int = Field(default=90, ge=5, le=300)


def _verify(request: Request, user: str) -> None:
    if not SECRET:
        raise HTTPException(status_code=503, detail="sandbox secret is not configured")
    timestamp = request.headers.get("x-hexai-ts", "")
    signature = request.headers.get("x-hexai-signature", "")
    try:
        if abs(time.time() - int(timestamp)) > 300:
            raise ValueError("stale")
    except ValueError:
        raise HTTPException(status_code=401, detail="invalid timestamp")
    expected = hmac.new(
        SECRET.encode(),
        f"{user}|{timestamp}|POST|/run".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=401, detail="invalid signature")


def _workspace(user: str) -> tuple[Path, Path]:
    if not USER_RE.match(user):
        raise HTTPException(status_code=400, detail="invalid user identifier")
    users_root = DATA_ROOT / "users"
    user_root = users_root / user
    users_root.mkdir(parents=True, exist_ok=True)
    user_root.mkdir(parents=True, exist_ok=True)
    for parent in (users_root, user_root):
        try:
            os.chown(parent, 10001, 10001)
            parent.chmod(0o755)
        except OSError:
            pass
    local_raw = user_root / "workspace"
    host_raw = HOST_DATA / "users" / user / "workspace"
    if local_raw.is_symlink() or host_raw.is_symlink():
        raise HTTPException(status_code=400, detail="workspace must not be a symlink")
    local = local_raw.resolve()
    host = host_raw.resolve()
    base = (DATA_ROOT / "users").resolve()
    if local != base and base not in local.parents:
        raise HTTPException(status_code=400, detail="workspace escapes data root")
    local.mkdir(parents=True, exist_ok=True)
    try:
        os.chown(local, 10001, 10001)
        local.chmod(0o700)
    except OSError:
        pass
    return local, host


@app.get("/healthz")
async def healthz() -> Dict[str, Any]:
    return {"ok": True, "image": IMAGE, "data": str(HOST_DATA)}


@app.post("/run")
async def run(body: RunBody, request: Request) -> JSONResponse:
    _verify(request, body.user)
    _, workspace = _workspace(body.user)
    if body.language == "python":
        command = ["python3", "-I", "-c", body.code]
    elif body.language == "shell":
        command = ["bash", "-lc", body.code]
    else:
        raise HTTPException(status_code=400, detail="unsupported language")

    name = "hexai-sandbox-" + uuid.uuid4().hex[:12]
    container = None
    timed_out = False
    exit_code = None
    try:
        container = client.containers.create(
            IMAGE,
            command=command,
            name=name,
            working_dir="/workspace",
            user="10001:10001",
            environment={
                "HOME": "/tmp",
                "TMPDIR": "/tmp",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1",
                "LANG": "C.UTF-8",
            },
            volumes={str(workspace): {"bind": "/workspace", "mode": "rw"}},
            network_disabled=True,
            read_only=True,
            tmpfs={"/tmp": "rw,nosuid,size=64m"},
            mem_limit="256m",
            memswap_limit="256m",
            pids_limit=64,
            nano_cpus=500000000,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            labels={"hexai.sandbox": "1", "hexai.user": body.user},
        )
        container.start()
        try:
            result = container.wait(timeout=body.timeout + 5)
            exit_code = int(result.get("StatusCode", 0))
        except Exception:
            timed_out = True
            container.kill()
            try:
                container.wait(timeout=10)
            except Exception:
                pass
        output = container.logs(stdout=True, stderr=True).decode("utf-8", "replace")
    except docker.errors.ImageNotFound:
        raise HTTPException(status_code=503, detail=f"sandbox image {IMAGE} is not available")
    except docker.errors.APIError as exc:
        raise HTTPException(status_code=500, detail=f"docker error: {str(exc)[:300]}")
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except Exception:
                pass

    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + f"\n[truncated {len(output) - MAX_OUTPUT} chars]"
    return JSONResponse(
        {
            "exit_code": exit_code,
            "timed_out": timed_out,
            "timeout": body.timeout,
            "output": output,
        }
    )
