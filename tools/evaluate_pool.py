"""Reproduce the article-pool experiment. Pass the release's nq-observed.json.gz."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pool_retrieval import pool_features, learned_scores

def run(path, output):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != "957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e":
        raise ValueError("Expected the pinned Natural Questions release extract")
    with gzip.open(path, "rt") as file:
        rows = json.load(file)["rows"]
    groups = {}
    keys = {}
    for row in rows:
        split = row["split"]
        keys.setdefault(split, set()).add(row["url"])
        gold = {a["candidate_index"] for a in row["annotations"] if a["candidate_index"] >= 0}
        if not gold:
            continue
        passages = [dict(text=c["text"], title=row["title"]) for c in row["candidates"]]
        x, lexical = pool_features(row["question"], passages)
        y = np.array([c["index"] in gold for c in row["candidates"]])
        groups.setdefault(split, []).append((x, lexical, y, row["url"]))
    assert all(keys[a].isdisjoint(keys[b]) for a,b in (("train","validation"),("train","test"),("validation","test")))
    training = groups["train"]
    model = GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=.08,
                                       min_samples_leaf=15, random_state=43)
    model.fit(np.concatenate([g[0] for g in training]), np.concatenate([g[2] for g in training]))
    forest = []
    for estimator in model.estimators_[:,0]:
        t = estimator.tree_
        forest.append([[int(t.feature[i]), float(t.threshold[i]), int(t.children_left[i]), int(t.children_right[i])]
                       if t.children_left[i] >= 0 else [-1, float(t.value[i].item())]
                       for i in range(t.node_count)])
    report = {"archive_sha256": digest, "splits": {}}
    for split in ("validation","test"):
        cases = groups[split]
        results = []
        for x, lexical, y, article in cases:
            scores = learned_scores(x, forest)
            np.testing.assert_allclose(model.decision_function(x), model._raw_predict_init(x).ravel()+model.learning_rate*scores)
            order = np.argsort(-scores, kind="stable")
            results.append([int(y[idx[:k]].any()) for k in (1,5) for idx in (lexical, order)])
        data = np.array(results)
        s = {"answerable":len(cases)}
        for k, (base, new) in zip((1,5), ((0,1),(2,3))):
            delta = data[:,new]-data[:,base]
            by_article = {}
            for d, case in zip(delta, cases):
                by_article.setdefault(case[3], []).append(d)
            cluster = np.array([[sum(ds),len(ds)] for ds in by_article.values()])
            rng = np.random.default_rng(43)
            sample = cluster[rng.integers(len(cluster),size=(10000,len(cluster)))].sum(axis=1)
            s[str(k)] = dict(article_order=sum(int(case[2][:k].any()) for case in cases), lexical=int(data[:,base].sum()), learned=int(data[:,new].sum()),
                             gained=int((delta>0).sum()), lost=int((delta<0).sum()),
                             delta_ci95=np.quantile(sample[:,0]/sample[:,1],[.025,.975]).tolist())
        report["splits"][split]=s
    output.mkdir(exist_ok=True,parents=True)
    (output/"pool_trees.json").write_text(json.dumps(forest,separators=(",",":"))+"\n")
    (output/"pool_results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    run(args.archive,args.output)
