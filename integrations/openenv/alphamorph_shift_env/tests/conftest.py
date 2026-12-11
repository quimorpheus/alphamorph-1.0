"""Shared fixtures: a real SHIFT OpenEnv server (uvicorn subprocess on a free local port) and the SHIFT v1 fixtures."""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PARENT = os.path.dirname(PKG)

try:
    import alphamorph_shift_env  # noqa: F401
except ImportError:   # running from a source checkout without installing
    sys.path.insert(0, PARENT)

FIXTURES = {   # byte-identical copies of the SHIFT v1 fixtures (9 validation cases + 1 presentation case)
    "shift_v1_cases.json": "56e3e16a841e522edf7b235b325df5a13243fd1fbaaa9d3937a741fc103a6186",
    "shift_v1_extra_cases.json": "74f95a87c771b7635efdad11391de382ad22a2fbf53114e67cca6f25c01f6f9b",
}


def load_fixture(name):
    p = os.path.join(HERE, "fixtures", name)
    with open(p, "rb") as f:
        raw = f.read()
    assert hashlib.sha256(raw).hexdigest() == FIXTURES[name], "fixture %s was modified" % name
    return json.loads(raw)


@pytest.fixture(scope="session")
def shift_cases():
    return load_fixture("shift_v1_cases.json")["cases"] + load_fixture("shift_v1_extra_cases.json")["cases"]


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="session")
def server_url():
    port = _free_port()
    env = dict(os.environ)
    env["PYTHONPATH"] = PARENT + os.pathsep + env.get("PYTHONPATH", "")
    env["SHIFT_MAX_SESSIONS"] = "16"
    log_path = os.path.join(tempfile.mkdtemp(prefix="shift-openenv-"), "server.log")
    log = open(log_path, "w")
    proc = subprocess.Popen([sys.executable, "-m", "alphamorph_shift_env.server.app", "--host", "127.0.0.1",
                             "--port", str(port)], env=env, stdout=log, stderr=subprocess.STDOUT)
    url = "http://127.0.0.1:%d" % port
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/health", timeout=1) as r:
                if r.status == 200:
                    break
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("server exited: %s" % open(log_path).read())
            time.sleep(0.2)
    else:
        proc.kill()
        raise RuntimeError("server did not become healthy")
    yield url
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log.close()


@pytest.fixture()
def client(server_url):
    from alphamorph_shift_env import ShiftEnv
    c = ShiftEnv(base_url=server_url).sync()
    c.connect()
    yield c
    c.close()
