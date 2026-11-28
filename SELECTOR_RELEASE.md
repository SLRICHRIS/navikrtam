---
license: apache-2.0
language:
  - en
datasets:
  - google-research-datasets/natural_questions
tags:
  - passage-ranking
  - information-retrieval
  - numpy
---

# navīkṛtam · v0.1.2

navīkṛtam is the 1,020,197-parameter NCM + SD-RAG passage selector. It runs on CPU and scores up to five retrieved passages for an English question. It returns the probability for each passage, the probability of abstention and the selected passage ID when the score passes its threshold. The Streamlit web app runs inference on the server using the verified FP32 checkpoint.

**Intended use is shadow evaluation.** Keep your current retriever serving users while you compare the selector's choices against reviewed citations. On 46 regulatory questions with retrieved candidates, the model ranked a publisher-cited provision first 16 times. Lexical retrieval did so 31 times. At its released threshold, the selector abstained on all 47 regulatory questions. There is no evidence here to support using its decisions unattended in a regulatory product.

## Streamlit web app

Open the deployed app, load a real example or enter an English question, and supply up to five passages in retrieval order. Select the ranking action to see the chosen passage or an abstention, along with the probability assigned to each candidate. The model runs on the host. The web browser does not download the weights.

The Community Cloud entry point is `streamlit_app.py` on the repository's `main` branch with Python 3.12. The dependency file is `requirements.txt`. A self-hosted copy can be started from the project directory:

```sh
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Streamlit provides the interactive interface. The separate FastAPI deployment provides the programmatic HTTP interface and a Prometheus scrape endpoint. Each process reports its own aggregate metrics. The Streamlit app accepts no external URLs and makes no legal determinations.

## Python package and a real example

Extract the source archive, open a terminal in the directory with this README and run these commands. A Python environment with NumPy is required. The examples work in PowerShell and in a POSIX shell.

```sh
python -m pip install .
python -m ncm_sd_rag --input examples/request.json
```

The companion Python wheel can also be installed directly with `python -m pip install ./ncm_sd_rag-0.1.2-py3-none-any.whl` from the directory containing that download. Neither method needs a model-hosting account. The wheel includes inference code and weights. The source bundle additionally contains the service, a training extract with upstream attribution, tests, and reproduction scripts.

The example contains a real Natural Questions query and the original retrieved passages. The annotated passage was missing from its shortlist. The response identifies the model with `model_name` set to `navīkṛtam` and `model_id` set to `navikrtam-1m-v0.1.2`. On this request, the model returns `"decision": "abstain"`, `"selected_id": null`, and a null probability of approximately 0.993. [Example and attribution](examples/README.md)

```python
import json
from pathlib import Path
from ncm_sd_rag import Selector

selector = Selector.load()
request = json.loads(Path("examples/request.json").read_text(encoding="utf-8"))
result = selector.predict(request["question"], request["candidates"])
print(result["decision"], result["selected_id"])
```

Pass the candidates in retriever order. Each needs a unique string `id` and passage `text`. A `title` is optional. The output preserves this order. Keep document dates, jurisdiction filters, corpus indexing and the source texts in your retrieval layer. This release contains the learned passage selector in that pipeline. Its output addresses a source passage, without generating legal prose.

## The released checkpoint

| Property | Value |
|---|---|
| Model ID | `navikrtam-1m-v0.1.2` |
| Training run | Two CPU MPI ranks, eight epochs, 328 Adam updates, batch size 32, seed 43 |
| Input | Up to five question–passage pairs, 512 lexical and hashed text features per pair |
| Network | Shared 1,024-unit encoder with leaky ReLU, 480-unit context projection with tanh, coarse group and fine passage heads |
| Decisions | Two passage pairs, one singleton, and abstention; conditional scores resolve members of each pair |
| Operating threshold | 0.93, chosen using 201 validation questions. The score is best-passage probability divided by the sum of best-passage and null probabilities. It has no demonstrated calibration as a probability of factual correctness. |
| Weights | `ncm_sd_rag/weights.npz`, 4,083,880 bytes, FP32, SHA-256 `79d5e6cee8e1524a9702c81f0a473befe0ca849b4b66ad1989fd437bdf81640a` |
| Training checkpoint | Step 328, manifest SHA-256 `f4de1686d89b9481b59f4a8982c3c712d7015016b3b3784c12617b01165e7ccf` |

Version 0.1.2 adds a Streamlit interface, a clean-wheel CI check, a documented HTTP error contract and process-level monitoring to the named v0.1.1 release. It uses the same step-328 training checkpoint. The runtime verifies the embedded weight digest before loading numerical arrays with pickling disabled. The dense export merges the two rank shards. All 11 trainable tensors come from the same step-328 checkpoint. This release contains one passage selector. Sentence-pointer weights belong to a different experiment.

## Evaluation

Training used author-published Natural Questions annotations and Wikipedia article passages. The extract contains 1,541 local training questions. The retriever returned the human-selected passage for 441, and 871 had a human null annotation. Those 1,312 questions were eligible for fitting. The 229 remaining answerable queries fell outside the shortlist and were excluded from training. No generated questions or labels are used. The local test split contains 189 questions, with no overlapping article title, article URL, normalized question or question ID across partitions. All three splits derive from a single upstream training shard.

| Measurement | Released selector | Comparator |
|---|---:|---:|
| Correct passage first among 88 answerable held-out questions, before abstention | 22/88 | Lexical retrieval 28/88 |
| Correct passage among accepted held-out selections | 3/18 | |
| Correct decisions including abstentions, all 189 held-out questions | 94/189 | Always abstain 101/189 |
| Cited provision first on the 46 nonempty regulator shortlists | 16/46 | Lexical retrieval 31/46 |
| Accepted selections on all 47 publisher questions | 0/47 | |

The held-out retriever found the annotated passage for 60 of the 88 answerable questions. The selector correctly abstained on 91 of the 101 human-labelled nulls. The regulatory set uses published questions with cited provisions, includes one empty shortlist and supplies no gold sentence spans. Language coverage beyond English, larger corpora and downstream legal outcomes have not been evaluated.

## Deploy and reproduce

On one x86-64 host, 567 sequential Python predictions across 189 real held-out requests took 0.95 ms at the median and 1.31 ms at the 95th percentile. This includes text encoding and excludes retrieval, network time and concurrency. The HTTP service was exercised over loopback. Its OCI image has a CI build and startup check; an image build was not run in the release workspace. [Benchmark script](tools/benchmark_inference.py) · [Raw timing measurements](reproduction/results/latency.json)

The HTTP service loads the model at startup. `POST /v1/rank` accepts the same request as the CLI. Readiness reports the loaded artifact. Follow the service instructions for binding to loopback, concurrency limits, and running behind an authenticated gateway. The public inference interface does not supply a regulatory knowledge base. [Service instructions](service/README.md)

The reproduction directory contains the pinned extract, its transformations and source identifiers, the MPI training code, and the evaluation results. The source and weight files are also listed by SHA-256 in `SHA256SUMS`. [Reproduction instructions](reproduction/README.md)

## License and credit

The original model code and weights are distributed under Apache-2.0 to the extent of the contributors’ rights. The Natural Questions extract and example passages retain CC BY-SA 3.0 with attribution to Google Research, the dataset authors and the relevant Wikipedia contributors. Each row preserves its source revision URL. [Project license](LICENSE) · [Notices](NOTICE) · [Data license](reproduction/project/training_data/CC-BY-SA-3.0.txt)
