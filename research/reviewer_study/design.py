"""Locked allocation for the private, fixed-corpus reviewer study."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUDY_VERSION = "reviewer-study-v1"
PLANNED_N = 32
DEADLINE_MS = 180_000


def roster():
    with (ROOT / "roster.csv").open(newline="", encoding="utf-8") as stream:
        rows = {r["reviewer_id"]: {"allocation_slot": int(r["allocation_slot"]),
                                   "token_sha256": r["token_sha256"], "provenance": "human"}
                for r in csv.DictReader(stream)}
    rows.update({
        "PILOT": {"allocation_slot": 0, "token_sha256": hashlib.sha256(b"PILOT-PRACTICE").hexdigest(),
                  "provenance": "pilot"},
        "TEST": {"allocation_slot": 1, "token_sha256": hashlib.sha256(b"TEST-AUTOMATED").hexdigest(),
                 "provenance": "synthetic"},
    })
    return rows


def schedule(slot, cases, key):
    """Return (case ID, arm code) in presentation order for one of four forms."""
    if type(slot) is not int or not 0 <= slot < PLANNED_N:
        raise ValueError("Unknown allocation slot")
    ids = [c["id"] for c in cases["cases"]]
    labels = {c["id"]: c["supported"] for c in key["cases"]}
    if len(ids) != 24 or len(set(ids)) != 24 or set(ids) != set(labels):
        raise ValueError("Expected one scoring key for each of 24 unique cases")
    by_label = {}
    for supported in (True, False):
        subset = [i for i in ids if labels[i] is supported]
        if len(subset) != 12:
            raise ValueError("Each form requires twelve cases per answerability class")
        by_label[supported] = sorted(subset, key=lambda i: hashlib.sha256(
            f"{STUDY_VERSION}/case-order/{i}".encode()).digest())

    order = []
    for i in range(12):
        labels_in_pair = (True, False) if i % 2 == 0 else (False, True)
        for supported in labels_in_pair:
            case_id = by_label[supported][i]
            arm_code = ("a", "b")[(i + int(supported) + slot % 2) % 2]
            order.append((case_id, arm_code))
    return order if slot % 4 < 2 else list(reversed(order))


def load_assignment(token):
    """Keep the answer key, condition names and coordinator roster off the page."""
    token_hash = hashlib.sha256(token.strip().upper().encode()).hexdigest()
    matched = [(rid, row) for rid, row in roster().items() if row["token_sha256"] == token_hash]
    if len(matched) != 1:
        raise ValueError("Enter a valid study code")
    reviewer_id, row = matched[0]
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    key = json.loads((ROOT / "key.json").read_text(encoding="utf-8"))
    index = {c["id"]: c for c in cases["cases"]}
    trials = []
    for case_id, arm in schedule(row["allocation_slot"], cases, key):
        case = index[case_id]
        texts = {p["id"]: p["text"] for p in case["passages"]}
        order = case["orders"][arm]
        if len(order) != len(texts) or set(order) != set(texts):
            raise ValueError("Invalid frozen passage order")
        trials.append({"case_id": case_id, "question": case["question"],
                       "passages": [{"id": pid, "text": texts[pid]} for pid in order]})
    return {"study_version": STUDY_VERSION, "reviewer_id": reviewer_id,
            "allocation_slot": row["allocation_slot"], "provenance": row["provenance"],
            "trials": trials}
