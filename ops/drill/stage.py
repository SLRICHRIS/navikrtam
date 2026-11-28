"""Run a synthetic export incident on a disposable, loopback-only staging checkout."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from playwright.sync_api import Error as BrowserError, sync_playwright

BASE = "800523a8d70a43a613d68d9f36d963baeeda6296"
APP = Path("stage").resolve()
TMP = Path(os.environ["RUNNER_TEMP"])
EVIDENCE = TMP / "drill-evidence"
STATE = TMP / "drill-control"
VIEWER = "staging-monitor"
ORIGIN = "http://127.0.0.1:18451"
ENTRY = "http://127.0.0.1:18452"
sys.path.insert(0, str(APP / "tools"))
import probe_review as probe


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def event(name, **details):
    with (EVIDENCE / "events.jsonl").open("a") as stream:
        stream.write(json.dumps({"event": name, "utc": now(), **details}) + "\n")
    print(name, flush=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=APP, text=True).strip()


def launch(name, args, env):
    with (STATE / (name + ".log")).open("ab") as log:
        proc = subprocess.Popen(args, cwd=APP, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    (STATE / (name + ".pid")).write_text(str(proc.pid))
    return proc


def stop(name):
    path = STATE / (name + ".pid")
    if path.exists():
        try:
            os.kill(int(path.read_text()), signal.SIGTERM)
        except ProcessLookupError:
            pass
        path.unlink()


def start_app():
    for _ in range(100):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", 18451)) != 0:
                break
        time.sleep(.1)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    proc = launch("app", [env.get("DRILL_APP_PYTHON", sys.executable), "-m", "streamlit", "run",
                          "streamlit_app.py", "--server.headless=true", "--server.address=127.0.0.1",
                          "--server.port=18451"], env)
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError("Staging app failed to start")
        try:
            with urlopen(ORIGIN + "/_stcore/health", timeout=1) as result:
                if result.read() == b"ok":
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(.2)
    raise RuntimeError("Staging health check timed out")


class ViewerBrowser:
    def __init__(self, browser):
        self.browser = browser

    def new_context(self, **kwargs):
        return self.browser.new_context(**kwargs, http_credentials={
            "origin": ENTRY, "username": VIEWER, "password": (STATE / "viewer").read_text(),
        })


def run_probe(revision, output=None):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["DRILL_BROWSER"])
        try:
            probe.journey(ViewerBrowser(browser), ENTRY, revision, output)
        finally:
            browser.close()


class WrongReviewedSource(Exception):
    pass


def watch():
    # Require the real downloaded file to fail on exactly the injected field.
    validate = probe.verify_export
    def validate_observation(payload):
        try:
            validate(payload)
        except ValueError:
            if payload.get("reviewer_source_id") != "2":
                raise
            validate(dict(payload, reviewer_source_id="1"))
            raise WrongReviewedSource from None

    probe.verify_export = validate_observation
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            try:
                run_probe(git("rev-parse", "HEAD"))
            except WrongReviewedSource:
                return now()
            except (BrowserError, probe.RevisionPending):
                # A process restart alone is insufficient to identify an export fault.
                pass
            time.sleep(2)
        raise TimeoutError("Authenticated monitor did not observe the specific export fault")
    finally:
        probe.verify_export = validate


def detect():
    if git("rev-parse", "HEAD") != BASE or git("status", "--porcelain"):
        raise RuntimeError("The disposable staging checkout must start at the clean release")
    STATE.mkdir(mode=0o700)
    EVIDENCE.mkdir()
    password = secrets.token_urlsafe(32)
    (STATE / "viewer").write_text(password)
    fixture = Path(__file__).with_name("viewer_proxy.py").resolve()
    start_app()
    proxy = launch("gateway", [sys.executable, str(fixture), "--upstream", ORIGIN, "--port", "18452"],
                   dict(os.environ, DRILL_VIEWER=VIEWER, DRILL_PASSWORD=password))
    for _ in range(60):
        if proxy.poll() is not None:
            raise RuntimeError("Staging viewer gateway failed to start")
        try:
            urlopen(ENTRY, timeout=1).close()
            raise RuntimeError("Anonymous staging access was allowed")
        except HTTPError as exc:
            if exc.code != 401:
                raise
            break
        except URLError:
            time.sleep(.2)
    else:
        raise RuntimeError("Viewer gate did not issue a challenge")
    run_probe(BASE, EVIDENCE / "baseline")
    event("baseline_passed", source_revision=BASE, anonymous_http=401)
    entry = APP / "streamlit_app.py"
    healthy = entry.read_text()
    field = '"reviewer_source_id": selected_id,'
    if healthy.count(field) != 1:
        raise RuntimeError("Release export format changed")
    with ThreadPoolExecutor(max_workers=1) as pool:
        observer = pool.submit(watch)
        fault_started = now()
        event("fault_rollout_started")
        stop("app")
        entry.write_text(healthy.replace(field, '"reviewer_source_id": "2",'))
        git("add", "streamlit_app.py")
        git("commit", "-m", "Staging drill: inject incorrect reviewed source in export")
        bad = git("rev-parse", "HEAD")
        (STATE / "bad").write_text(bad)
        start_app()
        event("fault_service_ready", source_revision=bad)
        observed = observer.result()
    write_json(EVIDENCE / "detection.json", {
        "event": "export_fault_detected", "reason": "review_contract",
        "run_id": os.environ["GITHUB_RUN_ID"], "head_sha": os.environ["GITHUB_SHA"],
        "fault_started_at_utc": fault_started, "detected_at_utc": observed,
        "staging_fault_revision": bad, "expected_source": "1", "downloaded_source": "2",
    })
    event("detection_recorded", detected_at_utc=observed)


def recover():
    try:
        bad_path = STATE / "bad"
        if not bad_path.exists():
            raise RuntimeError("No committed staging fault to roll back")
        bad = bad_path.read_text()
        if git("rev-parse", "HEAD") != bad:
            raise RuntimeError("Unexpected staging revision before rollback")
        event("rollback_started", acknowledgment_ref_seen=os.environ.get("DRILL_ACK_OBSERVED") == "true")
        stop("app")
        git("revert", "--no-edit", bad)
        if git("rev-parse", "HEAD^{tree}") != git("rev-parse", BASE + "^{tree}"):
            raise RuntimeError("Rollback did not restore the release tree")
        revision = git("rev-parse", "HEAD")
        start_app()
        run_probe(revision, EVIDENCE / "recovery")
        event("recovery_verified", source_revision=revision, tree=git("rev-parse", "HEAD^{tree}"))
    finally:
        stop("gateway")
        stop("app")
        (STATE / "viewer").unlink(missing_ok=True)


if __name__ == "__main__":
    {"detect": detect, "recover": recover}[sys.argv[1]]()
