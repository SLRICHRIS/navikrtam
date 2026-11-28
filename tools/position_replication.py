"""Run the frozen protocol in research/position_protocol.md."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
from external_retrieval_study import DIGESTS, NO_POSITION, normalize, train_control
from pool_retrieval import learned_scores, pool_features, trees

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def batch_scores(x, forest):
    scores = np.zeros(len(x))
    for tree in forest:
        f, threshold, left, right = tree
        node = np.zeros(len(x), dtype=int)
        while True:
            active = np.flatnonzero(f[node] >= 0)
            if not len(active):
                break
            current = node[active]
            go_left = x[active, f[current]].astype(float) <= threshold[current]
            node[active] = np.where(go_left, left[current], right[current])
        scores += threshold[node]
    return scores

def summarize(rows):
    rates = {}
    for method in ("full","ablated","bm25","permuted"):
        # Ten consecutive questions from each article, equally weighted.
        ranks = np.array([r[method] for r in rows]).reshape(len(rows),-1)
        rates[method] = np.stack([(ranks==1).mean(axis=1),(ranks<=5).mean(axis=1),
                                  (1/ranks).mean(axis=1)], axis=1).reshape(-1,10,3).mean(axis=1)
    comparisons = {}
    for label,a,b in (("ablation_gain","ablated","full"),("natural_position_gain","full","permuted")):
        delta = rates[a][:,0] - rates[b][:,0]
        # Each article contains 10 questions and 20 permutation replicates.
        counts = np.rint(delta*200).astype(int)
        np.testing.assert_allclose(counts/200,delta,atol=1e-12)
        rng=np.random.default_rng(43)
        exceed=0
        for start in range(0,199999,2000):
            signs=2*rng.integers(2,size=(min(2000,199999-start),len(delta)))-1
            exceed+=int((abs(signs@counts)>=abs(counts.sum())).sum())
        means=rng.choice(delta,size=(20000,len(delta))).mean(axis=1)
        comparisons[label]=dict(effect=float(delta.mean()),ci95=np.quantile(means,[.025,.975]).tolist(),
                                p=(exceed+1)/200000)
    ordered=sorted(comparisons.values(), key=lambda v:v["p"])
    ordered[0]["holm"]=min(1.,2*ordered[0]["p"])
    ordered[1]["holm"]=max(ordered[0]["holm"],ordered[1]["p"])
    return dict(articles=len(rows)//10,questions=len(rows),metrics=["hit@1","hit@5","MRR"],
                rates={k:v.mean(axis=0).tolist() for k,v in rates.items()},primary=comparisons)

def run(nq,dev1,dev2,external,out):
    for path, expected in zip((nq,dev1,dev2,external),(*DIGESTS,
            "80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8",
            "3527663986b8295af4f7fcdff1ba1ff3f72d07d61a20f487cb238a6ef92fd955")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(path)
    with gzip.open(nq,"rt") as f:
        original=json.load(f)["rows"]
    seen={normalize(r["title"]) for r in original}
    questions={normalize(r["question"]) for r in original}
    for file in (dev1,dev2):
        for a in json.loads(file.read_bytes())["data"]:
            seen.add(normalize(a["title"]))
            questions.update(normalize(q["question"]) for p in a["paragraphs"] for q in p["qas"])
    chunks,labels=[],[]
    for r in original:
        gold={a["candidate_index"] for a in r["annotations"] if a["candidate_index"]>=0}
        if r["split"]=="train" and gold:
            docs=[dict(title=r["title"],text=c["text"]) for c in r["candidates"]]
            chunks.append(pool_features(r["question"],docs)[0])
            labels.extend(c["index"] in gold for c in r["candidates"])
    control=train_control(np.concatenate(chunks),labels,NO_POSITION)
    forest=[]
    for tree in trees():
        f,t,l,r=np.array([node if len(node)==4 else [*node,0,0] for node in tree]).T
        forest.append((f.astype(int),t,l.astype(int),r.astype(int)))
    results=[]
    for a in sorted(json.loads(external.read_bytes())["data"], key=lambda a:digest(a["title"])):
        title=a["title"]
        docs=[dict(title=title.replace("_"," "),text=p["context"]) for p in a["paragraphs"]]
        qs=[(i,q) for i,p in enumerate(a["paragraphs"]) for q in p["qas"]
            if normalize(q["question"]) not in questions]
        if normalize(title) in seen or len(docs)<6 or len(qs)<10:
            continue
        rng=np.random.default_rng(int(digest(title)[:16],16))
        perms=[rng.permutation(len(docs)) for _ in range(20)]
        for gold,q in sorted(qs,key=lambda x:digest(x[1]["id"]))[:10]:
            x,lex=pool_features(q["question"],docs)
            variants=np.repeat(x[None,:,:],21,axis=0)
            for j,perm in enumerate(perms,1):
                variants[j,:,:2]=x[perm,:2]
            assert np.all(variants[:,:,NO_POSITION]==x[:,NO_POSITION])
            scores=batch_scores(variants.reshape(-1,x.shape[1]),forest).reshape(21,-1)
            np.testing.assert_allclose(scores[0],learned_scores(x,trees()),rtol=0,atol=0)
            rankings=np.argsort(-scores,axis=1,kind="stable")
            positions=np.argmax(rankings==gold,axis=1)+1
            ablated=np.argsort(-control.decision_function(x[:,NO_POSITION]),kind="stable")
            results.append(dict(title=title,id=q["id"],gold=gold,full=int(positions[0]),
                                permuted=positions[1:].tolist(),bm25=int(np.flatnonzero(lex==gold)[0])+1,
                                ablated=int(np.flatnonzero(ablated==gold)[0])+1))
        if len(results)==1000:
            break
    report=summarize(results)
    out.mkdir(exist_ok=True,parents=True)
    (out/"position_cases.jsonl").write_text("".join(json.dumps(r)+"\n" for r in results))
    (out/"position_results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("nq","dev1","dev2","external","out"):
        p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
