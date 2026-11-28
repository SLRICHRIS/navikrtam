"""Regenerate the frozen evidence-ordering study from the official SQuAD 2 training set."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

DATA_HASH = "68dcfbb971bd3e96d5b46c7177b16c1a4e7d4bdef19fb204502738552dede002"
NQ_HASH = "957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e"
SALT = "navikrtam-reviewer-study-1"
# All normalized article-title intersections across the two pinned corpora.
# No normalized questions intersect. Use --nq to recompute both checks.
NQ_INTERSECTIONS = {
    "ASCII", "Annelid", "Child_labour", "Czech_language", "East_India_Company",
    "Geography_of_the_United_States", "Immaculate_Conception", "Premier_League",
    "Protestantism", "St._John%27s,_Newfoundland_and_Labrador", "United_States_Army", "Xbox_360",
}
PINNED_FILES = {
    "pool_retrieval.py": "8381251a9c7da89ba1af35526776392f33e15e53e9b2a8dd2a552a9e47a9b6e0",
    "pool_trees.json": "331f6b8276c77738131d7ce7cbf5fac1b9eb8a21c71f93f945636d49b124de16",
    "ncm_sd_rag/features.py": "f84f52af2967c84acbde6d94376103edd600663b2e585af269356a1a7bbd3df7",
    "research/transfer_cases.jsonl": "a8b31c9f01675b3f4df40271ca8c6ad748dd13c328fbfd51352fdf712621ba03",
    "research/position_cases.jsonl": "33aa1c85c63f6f01b436c463d39a95e5cde872a02e135b32ef3381e0ae3dee99",
    "research/answerability_cases.jsonl": "a91a8761b377997d822bf12b862a207e7a853ea041c4789b405d16572b64d222",
}
# Pre-enrollment item QA. Retain upstream labels and replace doubtful questions.
SCREENED_OUT = {
    "5ad229fcd7d075001a4285ae": "The context names the critic even though the reference says unanswerable.",
    "5ad192db645df0001a2d200a": "Two adjoining snippets imply mercury as the requested cause.",
    "5ad5ffa05b96ef001a10affd": "The phrase about amalgamated schools allows an alternative reading of closed schools.",
    "5ad5ffa05b96ef001a10affa": "The negated time question permits an unspecified range of answers.",
    "5733e6d34776f4190066147c": "The candidate with the species count does not identify Portugal.",
    "5706109452bb891400689843": "The date qualifier occurs outside the snippet giving the railway name.",
}
BOUNDARY = re.compile(r'(?<=[.!?])\s+(?=[A-Z“"])')
ABBREVIATION = re.compile(r"(?:\b[A-Z]|\b(?:Mr|Mrs|Dr|Prof|St|Jr|Sr|Rev|Gen|No))\.$")
DEPENDENT_OPENING = re.compile(r"^(?:It|Its|He|His|She|Her|They|Their|These|This|Those|However|Therefore)\b")


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Unexpected version of {path}")


def fingerprint(value):
    return hashlib.sha256((SALT + value).encode("utf-8")).hexdigest()


def normalized(text):
    return " ".join(re.findall(r"\w+", unquote(text).replace("_", " ").casefold()))


def nq_overlap(articles, path):
    verify(path, NQ_HASH)
    with gzip.open(path, "rt") as stream:
        rows = json.load(stream)["rows"]
    titles = {normalized(row["title"]) for row in rows}
    questions = {normalized(row["question"]) for row in rows}
    overlap = {a["title"] for a in articles if normalized(a["title"]) in titles}
    if overlap != NQ_INTERSECTIONS or any(
        normalized(q["question"]) in questions for a in articles for p in a["paragraphs"] for q in p["qas"]
    ):
        raise ValueError("Pinned exclusion index does not match the two source corpora")


def get_units(text):
    # Keep the whole original paragraph. Protect initials and common abbreviations
    # from splitting (e.g., "Norman O. Brown"); reject incomplete final snippets.
    cuts = [m for m in BOUNDARY.finditer(text) if not ABBREVIATION.search(text[:m.start()])]
    if len(cuts) != 4 or not re.search(r'[.?!][)"”’\]]*$', text):
        return []
    starts = [0] + [c.end() for c in cuts]
    ends = [c.start() for c in cuts] + [len(text)]
    units = [(a, b, text[a:b]) for a, b in zip(starts, ends)]
    return units if all(8 <= len(s.split()) <= 65 for _, _, s in units) else []


def eligible_case(question, units, context):
    if question["id"] in SCREENED_OUT:
        return None
    if question["is_impossible"]:
        return [] if not question["answers"] else None
    gold = set()
    answers = []
    for answer in question["answers"]:
        start = answer["answer_start"]
        end = start + len(answer["text"])
        if start < 0 or end <= start or answer["text"] != context[start:end]:
            return None
        matches = [i for i, (a, b, _) in enumerate(units) if a <= start and end <= b]
        if len(matches) != 1:
            return None
        gold.add(matches[0])
        answers.append(normalized(answer["text"]))
    if not gold or any(DEPENDENT_OPENING.match(units[i][2]) for i in gold):
        return None
    # Another snippet containing an identical answer could also merit credit.
    # Exclude such cases unless that snippet was independently annotated.
    for i, (_, _, snippet) in enumerate(units):
        if i not in gold and any(f" {a} " in f" {normalized(snippet)} " for a in answers):
            return None
    return sorted(gold)


def choose_question(article, supported, used_questions):
    candidates = []
    for paragraph in article["paragraphs"]:
        units = get_units(paragraph["context"])
        if not units:
            continue
        for question in paragraph["qas"]:
            if question["is_impossible"] == supported or normalized(question["question"]) in used_questions:
                continue
            gold = eligible_case(question, units, paragraph["context"])
            if gold is not None:
                candidates.append((fingerprint(question["id"]), question, units, gold))
    return min(candidates, key=lambda item: item[0], default=None)


def generate(squad, nq, root, out):
    verify(squad, DATA_HASH)
    for path, digest in PINNED_FILES.items():
        verify(root / path, digest)
    sys.path.insert(0, str(root))
    from pool_retrieval import pool_features, retrieve

    articles = sorted(json.loads(squad.read_bytes())["data"], key=lambda a: fingerprint(a["title"]))
    if nq is not None:
        nq_overlap(articles, nq)
    blocked = {normalized(title) for title in NQ_INTERSECTIONS}
    for name, field in [
        ("transfer_cases.jsonl", "title"), ("position_cases.jsonl", "title"), ("answerability_cases.jsonl", "article")
    ]:
        for line in (root / "research" / name).read_text(encoding="utf-8").splitlines():
            blocked.add(normalized(json.loads(line)[field]))

    display, scores, used_questions = [], [], set()
    for number in range(24):
        supported = number % 2 == 0
        for article in articles:
            title = article["title"]
            if normalized(title) in blocked:
                continue
            candidate = choose_question(article, supported, used_questions)
            if candidate is None:
                continue
            _, q, units, gold = candidate
            question = q["question"].strip()  # Same trimming as the production article-input form.
            docs = [{"id": f"p{i}", "title": "", "text": s} for i, (_, _, s) in enumerate(units, 1)]
            learned = [doc["id"] for doc in retrieve(question, docs)]
            _, bm25_order = pool_features(question, docs)
            lexical = [docs[i]["id"] for i in bm25_order]
            if len(set(learned)) != 5 or set(learned) != set(lexical):
                raise ValueError("Rankers returned unequal candidate pools")
            case_id = "c" + fingerprint(q["id"])[:12]
            display.append({
                "id": case_id, "question": question,
                "passages": [{"id": doc["id"], "text": doc["text"]} for doc in docs],
                "orders": {"a": learned, "b": lexical},
            })
            scores.append({
                "id": case_id, "supported": supported, "gold_passage_ids": [docs[i]["id"] for i in gold],
                "squad_id": q["id"], "title": title,
            })
            blocked.add(normalized(title))
            used_questions.add(normalized(question))
            break
        else:
            raise ValueError("Insufficient distinct eligible articles")
    if len({case["id"] for case in display}) != 24:
        raise ValueError("Study ID collision")
    results = {
        "cases.json": {"schema_version": 1, "cases": sorted(display, key=lambda c: c["id"])},
        "key.json": {"schema_version": 1, "arms": {"a": "navikrtam", "b": "bm25"},
                     "cases": sorted(scores, key=lambda c: c["id"])},
    }
    out.mkdir(exist_ok=True, parents=True)
    for name, data in results.items():
        (out / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--squad", type=Path, required=True)
    parser.add_argument("--nq", type=Path, help="Verify the frozen overlap index against the original release extract")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    generate(args.squad, args.nq, args.repo.resolve(), args.out)
