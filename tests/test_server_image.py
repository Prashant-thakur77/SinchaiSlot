"""The server image holds what services/Dockerfile copies into it and nothing else. These tests lay out exactly those files in an empty
folder and start the programs of infra/deploy/compose.api.yml there: a file that only exists on a developer's machine is missed here,
and not on the server."""

import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from sinchai_api.settings import ROOT

SKIP = shutil.ignore_patterns("__pycache__", ".pio", "node_modules", ".pytest_cache", "data_cache")


@pytest.fixture(scope="module")
def image(tmp_path_factory):
    app = tmp_path_factory.mktemp("image") / "app"
    recipe = (ROOT / "services/Dockerfile").read_text().replace("\\\n", " ")
    for line in re.findall(r"^COPY (?!--from)(.+)$", recipe, re.M):
        *sources, target = line.split()
        for source in sources:
            found = sorted(ROOT.glob(source.removeprefix("./")))
            assert found, f"{source} is not there"
            for path in found:
                if path.is_dir():
                    shutil.copytree(path, app / target, ignore=SKIP, dirs_exist_ok=True)
                else:
                    (app / target).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, app / target)
    cache = ROOT / "reports" / "cache"  # the image trains the sun forecast while it is built; here the one of this machine will do
    if cache.exists():
        shutil.copytree(cache, app / "reports" / "cache", dirs_exist_ok=True)
    return app


def python(app, code: str) -> subprocess.CompletedProcess:
    paths = [app / "packages/schemas", *(p for p in sorted((app / "services").iterdir()) if p.is_dir())]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths)), "DATABASE_URL": f"sqlite:///{app}/image.db",
           "APP_ENV": "production", "LIVE_SKY": "false", "KEEP_DAY": "true", "API_TOKEN": "t" * 32, "EDGE_SECRET": "e" * 32, "LEDGER_KEY": "l" * 32}
    return subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=app, env=env, capture_output=True, text=True, timeout=400)


def test_the_server_starts_from_the_files_of_its_image_and_every_page_gets_its_answer(image):
    done = python(image, """
import json
from fastapi.testclient import TestClient
from sinchai_api.main import app
from sinchai_api.settings import ROOT
visitor = {"X-Village": "imagetest"}
with TestClient(app) as c:
    paths = sorted(r.path for r in app.routes if "GET" in getattr(r, "methods", ()) and r.path.startswith(("/api/", "/health")) and "{" not in r.path)
    answers = {p: c.get(p, headers=visitor).status_code for p in paths if p != "/api/events"}  # that one never ends
    evening = c.post("/api/demo/next-morning", headers=visitor).status_code
    state = c.get("/api/state", headers=visitor).json()
print("RESULT" + json.dumps({"root": str(ROOT), "answers": answers, "morning": evening, "day_no": state["day_no"], "of_days": state["of_days"]}))
""")
    assert "RESULT" in done.stdout, done.stderr[-3000:]
    r = json.loads(done.stdout.split("RESULT")[1])
    assert r["root"] == str(image), "the test ran the code of another folder"
    assert len(r["answers"]) >= 30
    assert {p: s for p, s in r["answers"].items() if s in (404, 503) or s >= 500} == {}
    assert (r["morning"], r["day_no"], r["of_days"]) == (200, 2, 7)


def test_the_drive_and_the_box_start_from_the_files_of_the_image(image):
    done = python(image, """
import sinchai_devices.sim_server, sinchai_edge.run
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices import commissioning
AltivarModel()
print("SETTINGS", len(commissioning.settings()))
""")
    assert "SETTINGS" in done.stdout, done.stderr[-3000:]
