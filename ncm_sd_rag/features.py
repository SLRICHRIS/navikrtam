"""Exact text features and shortlist decision rule used during training."""
from collections import Counter
import math
import re
from zlib import crc32

import numpy as np

from .network import FEATURES, SLOTS


_STOP = frozenset(
    "a an and are as at be by do does for from how i in is it may of on or shall should that the these this to under what when where which who with within would".split()
)
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def words(text):
    return [w for w in _WORD.findall(text.casefold()) if w not in _STOP]


def _hashed(counts, width):
    """Signed log-frequency feature hashing, independently normalized per field."""
    result = [0.0] * width
    for token, count in counts.items():
        h = crc32(token.encode("utf-8"))
        weighted = 1.0 + math.log(count)
        result[h % width] += -weighted if h & 0x80000000 else weighted
    norm = math.sqrt(sum(v * v for v in result))
    if norm:
        return [v / norm for v in result]
    return result


def _ngram_counts(tokens):
    result = Counter(tokens)
    result.update(a + "\x1f" + b for a, b in zip(tokens, tokens[1:]))
    return result


def encode(question, ranked_records):
    """Encode up to five already-ranked source records into (5,512) and a mask.

    Channels 0:16 are bounded lexical statistics. The remaining four blocks
    encode query unigrams/bigrams (112), title unigrams/bigrams (64), body
    unigrams/bigrams (192) and shared content unigrams/bigrams (128).
    """
    if len(ranked_records) > SLOTS:
        raise ValueError("encode accepts at most five ranked source records")
    x = np.zeros((SLOTS, FEATURES), dtype=np.float32)
    mask = np.zeros(SLOTS, dtype=np.bool_)
    all_q = _WORD.findall(question.casefold())
    q = words(question)
    qs = set(q)
    q2 = set(zip(q, q[1:]))
    q_count = max(1, len(qs))
    number_terms = {w for w in q if w.isdecimal()}
    query_hash = _hashed(_ngram_counts(all_q),112)
    for i, record in enumerate(ranked_records):
        title = _WORD.findall(record.get("title", "").casefold())
        raw_text = record["text"]
        body = _WORD.findall(raw_text.casefold())
        useful = words(raw_text)
        bf = Counter(useful)
        ts = set(title)
        hit = qs.intersection(bf)
        title_hit = qs.intersection(ts)
        bg = set(zip(useful, useful[1:]))
        bi_hit = q2.intersection(bg)
        windows = (useful[start:start+40] for start in range(0, len(useful), 20))
        peak = max((len(qs.intersection(block)) for block in windows), default=0)
        intersection = Counter()
        for token in sorted(hit | title_hit):
            intersection[token] = min(6, bf[token]) + int(token in title_hit)
        for first, second in sorted(bi_hit):
            intersection[first+"\x1f"+second] = 1
        x[i, :16] = (
            len(hit) / q_count,
            len(title_hit) / q_count,
            len(bi_hit) / max(1,len(q2)),
            len(hit) / math.sqrt(q_count * max(1,len(bf))),
            len(title_hit) / math.sqrt(q_count * max(1,len(ts))),
            sum(min(bf[t],3) for t in hit) / (3 * q_count),
            peak / q_count,
            len(qs.intersection(useful[:30])) / q_count,
            len(qs.intersection(useful[-30:])) / q_count,
            len(number_terms.intersection(bf)) / max(1,len(number_terms)),
            math.tanh(len(all_q)/20),
            math.tanh(len(title)/20),
            math.tanh(len(body)/200),
            len(bf) / max(1, len(useful)),
            math.tanh(sum(t.isdecimal() for t in body)/6),
            1.0 / (i+1),
        )
        x[i,16:128] = query_hash
        x[i,128:192] = _hashed(_ngram_counts(title), 64)
        x[i,192:384] = _hashed(_ngram_counts(body), 192)
        x[i,384:512] = _hashed(intersection, 128)
        mask[i] = True
    return x, mask


def best_and_confidence(probs, mask):
    """Return the best valid slot and its relative mass versus the null action."""
    valid = np.flatnonzero(mask)
    if not len(valid):
        return -1, 0.0
    slot = int(valid[np.argmax(probs[valid])])
    score, null = float(probs[slot]), float(probs[SLOTS])
    if score <= 0:
        return -1, 0.0
    return slot, score / (score + null)


def decide(probs, mask, threshold):
    slot, confidence = best_and_confidence(probs, mask)
    return slot if confidence >= threshold else -1


