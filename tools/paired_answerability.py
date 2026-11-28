"""Evaluate frozen selector on matched SQuAD 2.0 questions about the same paragraph."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import re
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ncm_sd_rag import Selector
from ncm_sd_rag.features import words

def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))

def key(text):
    return hashlib.sha256(text.encode()).hexdigest()

def main(nq, old, new, output):
    paths = [nq,old,new]
    hashes = ["957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e",
              "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9",
              "80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8"]
    for path,digest in zip(paths,hashes):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("Unexpected benchmark file: "+path.name)
    with gzip.open(nq,"rt") as f:
        original=json.load(f)["rows"]
    prior_ids={json.loads(line)["id"] for line in (ROOT/"research/transfer_cases.jsonl").read_text().splitlines()}
    prior_questions={normalized(q["question"]) for a in json.loads(old.read_bytes())["data"]
                     for p in a["paragraphs"] for q in p["qas"] if q["id"] in prior_ids}
    if len(prior_ids)!=960:
        raise ValueError("Expected 960 earlier external test IDs")
    prior_questions.update(normalized(r["question"]) for r in original)
    selector=Selector.load()
    results=[]
    for article in json.loads(new.read_bytes())["data"]:
        pairs=[]
        for p in article["paragraphs"]:
            qs=[q for q in p["qas"] if normalized(q["question"]) not in prior_questions and q["id"] not in prior_ids]
            positive=[q for q in qs if not q["is_impossible"] and q["answers"]]
            negative=[q for q in qs if q["is_impossible"]]
            if positive and negative:
                pairs.append((key(p["context"]),p,min(positive,key=lambda q:key(q["id"])),
                              min(negative,key=lambda q:key(q["id"]))))
        for digest,p,pos,neg in sorted(pairs,key=lambda row:row[0])[:20]:
            row={"article":article["title"],"paragraph_sha256":digest}
            passage={"id":"1","title":article["title"].replace("_"," "),"text":p["context"]}
            for label,q in (("answerable",pos),("unanswerable",neg)):
                pred=selector.predict(q["question"],[passage])
                terms=set(words(q["question"]))
                overlap=len(terms.intersection(words(p["context"]))) / max(1,len(terms))
                row[label]={"id":q["id"],"overlap":overlap,"score":pred["confidence"],"selected":pred["decision"]=="selected"}
            results.append(row)
    articles=sorted({row["article"] for row in results})
    metrics=[]
    for r in results:
        a,b=r["answerable"],r["unanswerable"]
        metrics.append([int(a["selected"]), int(b["selected"]),
                        (a["score"]>b["score"])+0.5*(a["score"]==b["score"]),
                        (a["overlap"]>b["overlap"])+0.5*(a["overlap"]==b["overlap"])])
    values=np.array(metrics)
    blocks=np.array([values[[r["article"]==t for r in results]].mean(axis=0) for t in articles])
    blocks=np.column_stack([blocks,blocks[:,2]-blocks[:,3]])
    sample=np.random.default_rng(43).integers(len(blocks),size=(10000,len(blocks)))
    ci=np.quantile(blocks[sample].mean(axis=1),[.025,.975],axis=0)
    summary={"pairs":len(results),"articles":len(articles),"threshold":.93,
             "answerable_selected":int(values[:,0].sum()),"unanswerable_selected":int(values[:,1].sum()),
             "article_macro":{name:{"estimate":float(avg),"ci95":interval.tolist()}
                              for name,avg,interval in zip(["true_positive_rate","false_positive_rate","paired_concordance","overlap_concordance","model_minus_overlap"],
                                                           blocks.mean(axis=0),ci.T)}}
    output.mkdir(exist_ok=True,parents=True)
    (output/"answerability_cases.jsonl").write_text("".join(json.dumps(r)+"\n" for r in results))
    (output/"answerability_results.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("nq","squad1","squad2","output"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    main(args.nq,args.squad1,args.squad2,args.output)
