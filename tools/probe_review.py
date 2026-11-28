"""Verify a deployed evidence-review journey using only synthetic input."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout, sync_playwright

QUESTION = "Which room hosts the deployment workshop?"
PASSAGES = ["The deployment workshop meets in room Cedar.", "Lunch is served in the courtyard."]
APP_URL = "https://navikrtam.streamlit.app/"


class RevisionPending(Exception):
    pass


def verify_export(payload):
    sources = {p["id"]: p["text"] for p in payload["passages"]}
    if sources != dict(zip(("1", "2"), PASSAGES)) or len(payload["passages"]) != 2:
        raise ValueError("Exported passages differ from the submitted article")
    prediction = payload["model_prediction"]
    if not (payload["question"] == QUESTION and payload["reviewer_decision"] == "source_selected"
            and payload["reviewer_source_id"] == "1" and sorted(payload["review_order"]) == ["1", "2"]
            and payload["model_id"] == prediction["model_id"]
            and prediction["decision"] in {"abstain", "selected"}):
        raise ValueError("Exported review or prediction failed its contract")


def app_frame(page, timeout_seconds=60):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        for frame in page.frames:
            try:
                if frame.get_by_role("heading", name="navīkṛtam", exact=True).is_visible():
                    return frame
            except BrowserError as exc:
                # Community Cloud replaces its loading iframe during navigation.
                # Discard the obsolete handle and inspect the new frames.
                if not (frame.is_detached() or "Frame was detached" in str(exc)
                        or "Execution context was destroyed" in str(exc)):
                    raise
        page.wait_for_timeout(500)
    raise BrowserTimeout("Application heading did not appear")


def check_signed_out_entry(browser):
    """Check only the provider's anonymous access page for our private URL."""
    page = browser.new_page()
    try:
        page.goto(APP_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_url(re.compile(r"^https://share\.streamlit\.io/"), timeout=60000)
        body = page.locator("body")
        for signal in (r"sign in|log in", r"access|permission"):
            body.get_by_text(re.compile(signal, re.I)).first.wait_for(timeout=15000)
        location = urlsplit(page.url)
        if (location.scheme, location.hostname) != ("https", "share.streamlit.io"):
            raise ValueError("Streamlit did not finish on its expected access page")
        print("PASS: signed-out visitor reached Streamlit's access page. Application health and revision are unknown.")
    finally:
        page.close()


def journey(browser, url, expected_revision, output, operator_sign_in=False):
    started = time.monotonic()
    context = browser.new_context(accept_downloads=True)
    try:
        page = context.new_page()
        page.set_default_timeout(15000)
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        app = app_frame(page, 300 if operator_sign_in else 60)
        # Streamlit renders expanders as details/summary and its accessible role
        # varies by browser. Match their visible labels.
        app.get_by_text("Process metrics", exact=True).click()
        revision = app.get_by_text(re.compile(r"^Source revision: "))
        if expected_revision:
            try:
                revision.wait_for(timeout=5000)
            except BrowserTimeout as exc:
                raise RevisionPending("Waiting for build identification") from exc
            if revision.inner_text().strip() != f"Source revision: {expected_revision}":
                raise RevisionPending("Waiting for the requested revision")
        app.get_by_text("Retrieve from a full article", exact=True).click()
        app.get_by_role("textbox", name="Article question", exact=True).fill(QUESTION)
        app.get_by_role("textbox", name="Article passages, separated by blank lines").fill("\n\n".join(PASSAGES))
        app.get_by_role("button", name="Retrieve and rank", exact=True).click()
        reviewer = app.get_by_role("combobox", name="Which source supports the answer?")
        # Streamlit can replace a combobox during its final render pass. Wait
        # for the last result section before opening the menu, then reopen it
        # if that render dismissed the first click.
        app.get_by_text("Experimental model decision", exact=True).wait_for()
        option = app.get_by_role("option", name="Source 1", exact=True)
        for attempt in range(3):
            if reviewer.get_attribute("aria-expanded") != "true":
                reviewer.click()
            try:
                option.click(timeout=4000)
                break
            except BrowserTimeout:
                if attempt == 2:
                    raise
        with page.expect_download() as event:
            app.get_by_text("Download reviewed evidence", exact=True).click()
        download = event.value
        if download.failure() or download.suggested_filename != "navikrtam-review.json":
            raise ValueError("Review download failed or filename changed")
        verify_export(json.loads(Path(download.path()).read_bytes()))
        if output:
            # These process counters contain aggregate labels only. Keep user
            # input, passage content and the review download out of CI artifacts.
            metrics_button = app.get_by_text("Download Prometheus metrics", exact=True)
            if not metrics_button.is_visible():
                app.get_by_text("Process metrics", exact=True).click()
            with page.expect_download() as metrics_event:
                metrics_button.click()
            metrics = metrics_event.value
            if metrics.failure():
                raise ValueError("Metrics download failed")
            snapshot = Path(metrics.path()).read_text()
            for metric in ("navikrtam_rank_requests_total", "navikrtam_rank_success_duration_seconds_count"):
                if not any(line.startswith(metric) for line in snapshot.splitlines()):
                    raise ValueError("Required service metric missing")
            output.mkdir(parents=True, exist_ok=True)
            (output / "process.prom").write_text(snapshot)
            (output / "probe.json").write_text(json.dumps({
                "checked_at_utc": datetime.now(timezone.utc).isoformat(),
                "source_revision": expected_revision,
                "duration_seconds": round(time.monotonic() - started, 3),
                "result": "passed",
            }, indent=2) + "\n")
        print("PASS: submitted article, ranked two passages, reviewed source 1 and validated downloaded JSON")
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=APP_URL)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--private-entry", action="store_true", help="Check only the signed-out Streamlit access page")
    mode.add_argument("--operator-sign-in", action="store_true", help="Open a temporary visible browser for an invited viewer")
    parser.add_argument("--expected-revision")
    parser.add_argument("--output", type=Path, help="Directory for aggregate metrics and probe metadata")
    parser.add_argument("--browser-path", help="Optional system Chromium for local verification")
    parser.add_argument("--rollout-wait", type=int, default=0, help="Seconds to retry a pending deployment")
    args = parser.parse_args()
    if args.expected_revision and not re.fullmatch(r"[0-9a-f]{40}", args.expected_revision):
        parser.error("expected revision must be a full Git commit SHA")
    if args.private_entry and (args.url != APP_URL or args.expected_revision or args.output or args.rollout_wait):
        parser.error("private-entry checks only the access page at the fixed deployment URL")
    if args.operator_sign_in:
        if args.url != APP_URL or not args.expected_revision:
            parser.error("operator-sign-in requires the fixed production URL and an expected revision")
        print("Sign in to Streamlit in the temporary browser. The probe will continue when the app opens.", flush=True)
    deadline = time.monotonic() + args.rollout_wait
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser_path, headless=not args.operator_sign_in)
        try:
            if args.private_entry:
                check_signed_out_entry(browser)
                return
            while True:
                try:
                    journey(browser, args.url, args.expected_revision, args.output, args.operator_sign_in)
                    return
                except (RevisionPending, BrowserTimeout):
                    if time.monotonic() >= deadline:
                        raise
                    print("Deployment or browser interaction pending; retrying in 20 seconds", flush=True)
                    time.sleep(20)
        finally:
            browser.close()


if __name__ == "__main__":
    main()

