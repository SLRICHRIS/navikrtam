"""Rank source-ordered passages from one English article before five-slot inference."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import numpy as np
from ncm_sd_rag.features import words

def pool_features(question, passages):
    query = set(words(question))
    rows, counts, lengths = [], [], []
    df = Counter()
    for i, passage in enumerate(passages):
        text = passage["text"]
        tokens = words(text)
        counts.append(Counter(w for w in tokens if w in query))
        df.update(counts[-1].keys())
        lengths.append(len(tokens))
        prefix = tokens[:40]
        rows.append([math.log1p(i), i / max(1, len(passages)-1),
                     math.log1p(len(tokens)), len(set(prefix) & query),
                     len(counts[-1]), sum(counts[-1].values()),
                     math.log1p(text.count(".")), math.log1p(text.count(",")),
                     math.log1p(sum(t.isdecimal() for t in tokens)),
                     len(query & set(words(passage.get("title", ""))))])
    average = max(1, sum(lengths) / len(rows))
    n = len(rows)
    for row, tf, length in zip(rows, counts, lengths):
        norm = 1.5 * (0.25 + 0.75 * length / average)
        score = sum(math.log1p((n-df[w]+0.5)/(df[w]+0.5)) * f*2.5/(f+norm)
                    for w,f in tf.items())
        row.append(score + 0.35 * row[-1])
    features = np.array(rows, dtype=np.float32)
    order = np.argsort(-np.array([row[-1] for row in rows]), kind="stable")
    ranks = np.empty(n, dtype=int)
    ranks[order] = np.arange(n)
    return np.column_stack([features, np.log1p(ranks)]).astype(np.float32), order

@lru_cache(maxsize=1)
def trees():
    raw = Path(__file__).with_name("pool_trees.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "331f6b8276c77738131d7ce7cbf5fac1b9eb8a21c71f93f945636d49b124de16":
        raise ValueError("Article retriever weights failed integrity verification")
    return json.loads(raw)

def learned_scores(features, forest):
    scores = np.zeros(len(features))
    for tree in forest:
        for i, row in enumerate(features):
            node = 0
            while tree[node][0] >= 0:
                feature, threshold, left, right = tree[node]
                node = left if float(row[feature]) <= threshold else right
            scores[i] += tree[node][1]
    return scores

def retrieve(question, passages):
    if not passages:
        return []
    features, _ = pool_features(question, passages)
    return [passages[i] for i in np.argsort(-learned_scores(features, trees()), kind="stable")[:5]]
