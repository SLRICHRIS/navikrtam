"""Experimental review ordering for Natural Questions-style shortlists."""
import numpy as np
from ncm_sd_rag.features import encode

def review_features(question, candidates):
    encoded, _ = encode(question, candidates)
    rows = []
    for slot, item in enumerate(candidates):
        body = item["text"]
        tokens = body.split()
        n = max(1, len(tokens))
        punctuation = [min(body.count(mark), 20) / 20 for mark in (".", ",", ":", "(", "|")]
        rows.append([*encoded[slot, :16], *punctuation,
                     min(n, 600) / 600, sum(t.istitle() for t in tokens) / n,
                     sum(t.isdecimal() for t in tokens) / n])
    return np.asarray(rows, dtype=float)

def review_order(question, candidates):
    if not candidates:
        return []
    scores = review_features(question, candidates) @ COEFFICIENTS
    return [candidates[i] for i in np.argsort(-scores, kind="stable")]
COEFFICIENTS = [0.651250047978564, 0.0, -0.19840573505713266, -3.0943510504429432, 0.0, 0.9299631323766882, 2.3381160037790725, 1.0690105381239963, -0.09393886629472473, 0.014715775998408297, 0.0, 0.0, -0.8596668604701021, 0.864399345391191, 0.6405469694324715, 0.8686841210023767, 0.5359595287768548, 1.3287358353148329, 0.7584555363456925, 0.4711485582922143, 0.0, -2.7240734448939827, -0.09575809232273023, 2.6708853168837723]
