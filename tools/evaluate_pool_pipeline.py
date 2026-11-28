"""Compare full retrieval-to-decision paths on the pinned test split."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pool_retrieval import pool_features, retrieve
from ncm_sd_rag import Selector

def run(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != "957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e":
        raise ValueError("Expected pinned archive")
    with gzip.open(path, "rt") as f:
        rows = json.load(f)["rows"]
    model = Selector.load()
    stats = {name: dict(questions=0, selected=0, correct_selected=0, correct_null=0)
             for name in ("bm25", "learned")}
    for row in rows:
        if row["split"] != "test":
            continue
        pool = [dict(id=str(c["index"]), title=row["title"], text=c["text"]) for c in row["candidates"]]
        gold = {str(a["candidate_index"]) for a in row["annotations"] if a["candidate_index"] >= 0}
        _, order = pool_features(row["question"], pool)
        for name, docs in (("bm25", [pool[i] for i in order[:5]]), ("learned", retrieve(row["question"],pool))):
            result = model.predict(row["question"], docs)
            s = stats[name]
            s["questions"] += 1
            s["selected"] += result["decision"] == "selected"
            s["correct_selected"] += result["selected_id"] in gold
            s["correct_null"] += not gold and result["decision"] == "abstain"
    print(json.dumps(stats,indent=2))
if __name__ == "__main__":
    run(Path(sys.argv[1]))
