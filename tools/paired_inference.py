"""Post hoc paired inference on the two published external benchmark case files."""
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1] / "research"
DRAWS = 199999
SEED = 20261128

def concordance(pair, key):
    a, b = (pair[label][key] for label in ("answerable", "unanswerable"))
    return float(a > b) + 0.5 * (a == b)

def analyze(blocks):
    # Article means are integer half-hit counts divided by 20. Scale to integers
    # so ties with the observed randomization statistic compare exactly.
    x = np.array([np.mean(v) for v in blocks.values()])
    z = np.rint(x * 40).astype(int)
    np.testing.assert_allclose(z / 40, x, atol=1e-12)
    rng = np.random.default_rng(SEED)
    exceed = 0
    for start in range(0, DRAWS, 2000):
        signs = 2*rng.integers(2, size=(min(2000,DRAWS-start), len(z))) - 1
        exceed += int(np.sum(np.abs(signs @ z) >= abs(z.sum())))
    boot = rng.choice(x, size=(20000,len(x))).mean(axis=1)
    loo = (x.sum()-x)/(len(x)-1)
    wins, losses = int(sum(z>0)), int(sum(z<0))
    return dict(articles=len(x), effect_pp=100*x.mean(),
                ci95_pp=(100*np.quantile(boot,[.025,.975])).tolist(),
                wins_losses_ties=[wins,losses,len(x)-wins-losses],
                signflip_p=(exceed+1)/(DRAWS+1),
                article_sign_p=binomtest(wins,wins+losses).pvalue if wins+losses else 1.,
                leave_one_out_pp=[100*loo.min(),100*loo.max()])

def main():
    tests = defaultdict(lambda:defaultdict(list))
    for line in (ROOT/"transfer_cases.jsonl").read_text().splitlines():
        row=json.loads(line)
        for name,method,k in (("BM25 minus frozen at rank 1","bm25",1),
                              ("BM25 minus frozen at rank 5","bm25",5),
                              ("Position ablation minus frozen at rank 1","no_explicit_position",1)):
            ranks=row["ranks"]
            tests[name][row["title"]].append(int(ranks[method]<=k)-int(ranks["frozen"]<=k))
    for line in (ROOT/"answerability_cases.jsonl").read_text().splitlines():
        row=json.loads(line)
        c=concordance(row,"score")
        for name,d in (("Model concordance minus chance",c-.5),
                       ("Model minus overlap concordance",c-concordance(row,"overlap")),
                       ("Supported minus unsupported acceptance",int(row["answerable"]["selected"])-int(row["unanswerable"]["selected"]))):
            tests[name][row["article"]].append(d)
    result={}
    for name,blocks in tests.items():
        assert len(blocks) in (35,48) and all(len(v)==20 for v in blocks.values())
        result[name]=analyze(blocks)
    # Holm step-down adjusted p-values, one family spanning both studies.
    ordered=sorted(result.values(),key=lambda r:r["signflip_p"])
    running=0.
    for i,r in enumerate(ordered):
        running=max(running,(len(ordered)-i)*r["signflip_p"])
        r["holm_p"]=min(1.,running)
    (ROOT/"paired_inference.json").write_text(json.dumps(result,indent=2)+"\n")
    for key,r in result.items():
        print(key,round(r["effect_pp"],2),np.round(r["ci95_pp"],2),r["signflip_p"],r["holm_p"],r["wins_losses_ties"],r["article_sign_p"])
if __name__=="__main__":
    main()
