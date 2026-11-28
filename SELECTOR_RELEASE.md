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

The Community Cloud deployment uses Python 3.12 and runs the Streamlit entry point on the repository’s main branch. From a Git checkout, start the same entry point locally. [Application source](streamlit_app.py) · [Runtime dependencies](requirements.txt)

```sh
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

The hosted Streamlit application runs the selector in its own process. An operator can export aggregate metrics from its **Process metrics** panel. The v0.1.2 source bundle also includes a separately runnable FastAPI service. [Operations runbook](ops/reliability.md)

## Python package and a real example

From the repository root or the extracted v0.1.2 source bundle, install the package and run the bundled example.

```sh
python -m pip install .
python -m ncm_sd_rag --input examples/request.json
```

The wheel includes inference code and weights. To build it from this checkout, run `python -m pip wheel --no-deps --wheel-dir dist .` from the repository root. [Package configuration](pyproject.toml)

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

On one x86-64 host, 567 sequential Python predictions across 189 held-out requests took 0.95 ms at the median and 1.31 ms at the 95th percentile. Each call included input validation and text encoding. The timer excluded shortlisting, networking and process startup. A separate article benchmark includes retrieval, selection and reranking under concurrent load. [Archived selector timing summary](reproduction/results/latency.json) · [Article load study](research/article_load.md)

The separate `navikrtam-1m-0.1.2-streamlit.zip` source bundle contains the following resources. Paths in this table are relative to the extracted bundle root.

| Bundle path | Contents |
|---|---|
| `service/README.md` | Instructions for running the FastAPI service, including the rank, readiness and metrics endpoints |
| `tools/benchmark_inference.py` | Script for the sequential selector measurements reported above |
| `reproduction/README.md` | Steps for preparing data, training the model and reproducing the release evaluation |
| `reproduction/project/training_data/nq-observed.json.gz` | Pinned Natural Questions extract used in the release studies |
| `SHA256SUMS` | Integrity manifest for the original source bundle |

The GitHub research index links the evaluation protocols, scripts and result files available in this checkout. The installed-wheel check exercises the packaged selector outside the source tree. [Research index](research/README.md) · [Installed-wheel check](tools/check_installed_wheel.py)

## License and credit

The original model code and weights are distributed under Apache-2.0 to the extent of the contributors’ rights. The Natural Questions extract and example passages retain CC BY-SA 3.0 with attribution to Google Research, the dataset authors and the relevant Wikipedia contributors. Each row preserves its source revision URL. [Project license](LICENSE) · [Notices](NOTICE) · [Data license](reproduction/project/training_data/CC-BY-SA-3.0.txt)
