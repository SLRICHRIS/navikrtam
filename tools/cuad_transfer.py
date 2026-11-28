"""Run research/cuad_protocol.md on pinned CUAD and Natural Questions archives."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from external_retrieval_study import DIGESTS, NO_POSITION, train_control
from pool_retrieval import pool_features, learned_scores, trees

def windows(context):
    tokens = list(re.finditer(r"\S+", context))
    result = []
    for i in range(0,len(tokens),120):
        end = min(i+160,len(tokens))
        result.append((tokens[i].start(),tokens[end-1].end()))
        if end == len(tokens):
            break
    return np.array(result, dtype=int).reshape(-1,2)

def train(nq):
    with gzip.open(nq,"rt") as stream:
        rows=json.load(stream)["rows"]
    inputs, labels=[],[]
    for row in rows:
        gold={a["candidate_index"] for a in row["annotations"] if a["candidate_index"]>=0}
        if row["split"]=="train" and gold:
            docs=[dict(title=row["title"],text=c["text"]) for c in row["candidates"]]
            inputs.append(pool_features(row["question"],docs)[0])
            labels.extend(c["index"] in gold for c in row["candidates"])
    return train_control(np.concatenate(inputs),labels,NO_POSITION)

def infer(delta):
    rng=np.random.default_rng(43)
    exceed=0
    for start in range(0,199999,2000):
        signs=2*rng.integers(2,size=(min(2000,199999-start),len(delta)))-1
        exceed+=int((abs(signs@delta)>=abs(delta.sum())-1e-12).sum())
    means=rng.choice(delta,size=(20000,len(delta))).mean(axis=1)
    return dict(effect=float(delta.mean()),ci95=np.quantile(means,[.025,.975]).tolist(),
                p=(exceed+1)/200000)

def run(nq,archive,out):
    for path,digest in ((nq,DIGESTS[0]),(archive,"f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(path)
    model=train(nq)
    with ZipFile(archive) as z:
        articles=json.loads(z.read("test.json"))["data"]
    cases=[]
    counts=Counter()
    for article in articles:
        for paragraph in article["paragraphs"]:
            context=paragraph["context"]
            spans=windows(context)
            docs=[dict(title="",text=context[a:b]) for a,b in spans]
            for q in paragraph["qas"]:
                counts["questions"]+=1
                if not q["answers"]:
                    counts["unanswerable"]+=1
                    continue
                valid=[]
                for ann in q["answers"]:
                    a=ann["answer_start"]
                    b=a+len(ann["text"])
                    if b>a>=0 and context[a:b]==ann["text"]:
                        valid.append((a,b))
                    else:
                        counts["invalid_spans"]+=1
                if not valid:
                    counts["no_valid_span"]+=1
                    continue
                midpoint=np.zeros(len(spans),dtype=bool)
                complete=midpoint.copy()
                for a,b in valid:
                    center=(a+b-1)//2
                    midpoint|=(spans[:,0]<=center)&(center<spans[:,1])
                    complete|=(spans[:,0]<=a)&(b<=spans[:,1])
                x,lex=pool_features(q["question"],docs)
                orders=dict(bm25=lex,article_order=np.arange(len(docs)),
                            frozen=np.argsort(-learned_scores(x,trees()),kind="stable"),
                            ablated=np.argsort(-model.decision_function(x[:,NO_POSITION]),kind="stable"))
                ranks={}
                for name,order in orders.items():
                    ranks[name]={}
                    for measure,mask in (("midpoint",midpoint),("complete",complete)):
                        hits=np.flatnonzero(mask[order])
                        ranks[name][measure]=int(hits[0])+1 if len(hits) else None
                cases.append(dict(contract=article["title"],id=q["id"],windows=len(docs),ranks=ranks))
    grouped=defaultdict(list)
    for row in cases:
        grouped[row["contract"]].append(row)
    def rates(method,measure,k):
        return np.array([np.mean([(r["ranks"][method][measure] or np.inf)<=k for r in group])
                         for group in grouped.values()])
    comparisons={}
    for method,measure in (("ablated","midpoint"),("bm25","midpoint"),("ablated","complete")):
        comparisons[method+"_"+measure]=infer(rates(method,measure,1)-rates("frozen",measure,1))
    prev=0.
    for i,r in enumerate(sorted(comparisons.values(),key=lambda r:r["p"])):
        prev=max(prev,min(1,(3-i)*r["p"]))
        r["holm"]=prev
    results=dict(counts=dict(counts),scored=len(cases),contracts=len(grouped),
                 complete_oracle=float(rates("article_order","complete",float(1e12)).mean()),
                 scores={m:{s:[float(rates(m,s,k).mean()) for k in (1,5)]
                            for s in ("midpoint","complete")} for m in cases[0]["ranks"]},
                 comparisons=comparisons)
    out.mkdir(exist_ok=True,parents=True)
    (out/"cuad_cases.jsonl").write_text("".join(json.dumps(r)+"\n" for r in cases))
    (out/"cuad_results.json").write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps(results))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("nq","archive","out"):
        p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
