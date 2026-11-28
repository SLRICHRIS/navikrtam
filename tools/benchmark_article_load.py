"""Measure closed-loop CPU serving latency using real Natural Questions articles."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
from threading import Barrier
from time import perf_counter
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ncm_sd_rag import MODEL_ID, Selector
from pool_retrieval import retrieve
from review_ranker import review_order

DATA_SHA256 = "957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e"


def cases_from_archive(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DATA_SHA256:
        raise ValueError("Expected the release Natural Questions extract")
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        rows = json.load(stream)["rows"]
    eligible = []
    for row in rows:
        if row["split"] != "test":
            continue
        docs = [{"id": str(i), "title": row["title"], "text": c["text"].strip()}
                for i, c in enumerate(row["candidates"], 1) if c["text"].strip()]
        chars = sum(len(d["text"]) for d in docs) + 2 * max(0, len(docs) - 1)
        if (0 < len(docs) <= 400 and chars <= 500000 and
                max(len(d["text"]) for d in docs) <= 131072):
            eligible.append((row["id"], row["question"], docs))
    eligible.sort(key=lambda r: hashlib.sha256(str(r[0]).encode()).digest())
    if len(eligible) < 32:
        raise ValueError("Expected at least 32 eligible test requests")
    return eligible[:32]


def serve(selector, case):
    _, question, docs = case
    shortlist = retrieve(question, docs)
    decision = selector.predict(question, shortlist)
    review = review_order(question, shortlist)
    return (tuple(d["id"] for d in shortlist), decision["decision"], decision["selected_id"],
            tuple(d["id"] for d in review))


def run_level(selector, cases, expected, concurrency, repeats):
    start = Barrier(concurrency + 1)

    def client(i):
        elapsed_ms = []
        mismatches = 0
        start.wait()
        for j in range(i, len(cases) * repeats, concurrency):
            case_id = j % len(cases)
            before = perf_counter()
            actual = serve(selector, cases[case_id])
            elapsed_ms.append((perf_counter() - before) * 1000)
            mismatches += actual != expected[case_id]
        return elapsed_ms, mismatches

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(client, i) for i in range(concurrency)]
        before = perf_counter()
        start.wait()
        results = [f.result() for f in futures]
        seconds = perf_counter() - before
    times = [ms for durations, _ in results for ms in durations]
    return {"clients": concurrency, "requests": len(times), "seconds": round(seconds, 4),
            "requests_per_second": round(len(times) / seconds, 2),
            "p50_ms": round(float(np.percentile(times, 50)), 2),
            "p95_ms": round(float(np.percentile(times, 95)), 2),
            "max_ms": round(max(times), 2), "mismatches": sum(m for _, m in results)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    args = p.parse_args()
    cases = cases_from_archive(args.archive)
    selector = Selector.load()
    reference = [serve(selector, case) for case in cases]
    sizes = [len(case[2]) for case in cases]
    results = [run_level(selector, cases, reference, c, 8) for c in (1, 4, 8)]
    print(json.dumps({"model": MODEL_ID, "python": platform.python_version(), "numpy": np.__version__,
                      "machine": platform.machine(), "blas_threads_env": os.getenv("OPENBLAS_NUM_THREADS"),
                      "requests_per_round": len(cases), "min_passages": min(sizes),
                      "median_passages": float(np.median(sizes)), "max_passages": max(sizes),
                      "levels": results}, indent=2))
    if any(r["mismatches"] for r in results):
        raise SystemExit("Concurrent output differed from sequential reference")


if __name__ == "__main__":
    main()
