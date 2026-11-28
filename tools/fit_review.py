"""Fit on training questions only. Run from repo root with the reproduction archive."""
import gzip
import json
from pathlib import Path
import sys
import numpy as np
from sklearn.linear_model import LogisticRegression
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reproduction/project"))
from app.million_features import shortlist
from review_ranker import review_features

def main():
    path = ROOT / "reproduction/project/training_data/nq-observed.json.gz"
    with gzip.open(path, "rt") as stream:
        rows = json.load(stream)["rows"]
    groups = {}
    for row in rows:
        docs = [{"title": row["title"], "text": c["text"]} for c in row["candidates"]]
        positions = shortlist(row["question"], docs)
        gold = {a["candidate_index"] for a in row["annotations"] if a["candidate_index"] >= 0}
        if not gold:
            continue
        features = review_features(row["question"], [docs[i] for i in positions])
        labels = np.array([row["candidates"][i]["index"] in gold for i in positions])
        groups.setdefault(row["split"], []).append((features, labels))
    differences = [pos - neg for x, y in groups["train"] for pos in x[y] for neg in x[~y]]
    pairs = np.asarray(differences)
    model = LogisticRegression(C=1, fit_intercept=False, max_iter=1000)
    model.fit(np.concatenate([pairs, -pairs]), np.repeat([1, 0], len(pairs)))
    weights = model.coef_[0]
    print("COEFFICIENTS =", weights.tolist())
    for split in ("validation", "test"):
        cases = groups[split]
        print(split, "answerable", len(cases), "lexical", sum(int(y[0]) for x,y in cases),
              "review", sum(int(y[np.argmax(x @ weights)]) for x,y in cases))

if __name__ == "__main__":
    main()
