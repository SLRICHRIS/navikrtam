"""Run a locked, article-macro SQuAD v1.1 transfer study; see research/transfer.md."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pool_retrieval import pool_features, learned_scores, trees

DIGESTS = ("957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e",
           "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9")
STRUCTURE = [0, 1, 2, 6, 7, 8]
NO_POSITION = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11]

def normalize(text):
    return " ".join(re.findall(r"\w+", unquote(text).replace("_", " ").casefold()))

def train_control(x, y, columns):
    model = GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=.08,
                                       min_samples_leaf=15, random_state=43)
    return model.fit(x[:, columns], y)

def run(nq, squad, destination):
    for p, expected in zip((nq,squad), DIGESTS):
        if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected archive: {p.name}")
    with gzip.open(nq, "rt") as f:
        original = json.load(f)["rows"]
    seen = {normalize(r["title"]) for r in original}
    seen_questions = {normalize(r["question"]) for r in original}
    chunks, labels = [], []
    for r in original:
        gold = {a["candidate_index"] for a in r["annotations"] if a["candidate_index"] >= 0}
        if r["split"] == "train" and gold:
            docs = [dict(title=r["title"], text=c["text"]) for c in r["candidates"]]
            chunks.append(pool_features(r["question"],docs)[0])
            labels.extend(c["index"] in gold for c in r["candidates"])
    x = np.concatenate(chunks)
    shape = train_control(x, labels, STRUCTURE)
    no_pos = train_control(x, labels, NO_POSITION)
    predictions, excluded = [], []
    for article in json.loads(squad.read_bytes())["data"]:
        title = article["title"]
        paragraphs = article["paragraphs"]
        if normalize(title) in seen or len(paragraphs) <= 5:
            excluded.append(title)
            continue
        docs = [dict(title=title.replace("_"," "),text=p["context"]) for p in paragraphs]
        qs = [(i,q) for i,p in enumerate(paragraphs) for q in p["qas"]
              if normalize(q["question"]) not in seen_questions]
        qs.sort(key=lambda pair: hashlib.sha256(pair[1]["id"].encode()).digest())
        for i,q in qs[:20]:
            wrong = next(other for j,other in qs if i != j)
            f, bm25 = pool_features(q["question"],docs)
            wrong_f, _ = pool_features(wrong["question"],docs)
            scores = {"frozen":learned_scores(f,trees()), "wrong_question":learned_scores(wrong_f,trees()),
                      "structure_only":shape.decision_function(f[:,STRUCTURE]),
                      "no_explicit_position":no_pos.decision_function(f[:,NO_POSITION])}
            orders = {name:np.argsort(-v,kind="stable") for name,v in scores.items()}
            orders.update(bm25=bm25, article_order=np.arange(len(docs)))
            ranks = {name:int(np.flatnonzero(order == i)[0])+1 for name,order in orders.items()}
            predictions.append(dict(id=q["id"], title=title, gold=i, pool=len(docs),
                                    control_id=wrong["id"], ranks=ranks))
    titles = sorted({p["title"] for p in predictions})
    sample = np.random.default_rng(43).integers(len(titles),size=(10000,len(titles)))
    summary = {}
    for k in (1,5):
        by_method = {}
        for method in predictions[0]["ranks"]:
            by_method[method] = np.array([np.mean([p["ranks"][method]<=k for p in predictions
                                                    if p["title"]==t]) for t in titles])
        summary[k] = {}
        for method, rates in by_method.items():
            delta = by_method["frozen"] - rates
            summary[k][method] = dict(article_macro=float(rates.mean()),
                hits=sum(p["ranks"][method]<=k for p in predictions),
                frozen_minus_method_ci95=np.quantile(delta[sample].mean(axis=1),[.025,.975]).tolist())
    destination.mkdir(exist_ok=True,parents=True)
    (destination/"transfer_cases.jsonl").write_text("".join(json.dumps(p)+"\n" for p in predictions))
    report = dict(articles=len(titles), questions=len(predictions), excluded_articles=excluded, scores=summary)
    (destination/"transfer_results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("nq","squad","destination"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    run(args.nq,args.squad,args.destination)
