# navīkṛtam

navīkṛtam is a Python and Streamlit tool for finding supporting passages in an English document. Its CPU retriever ranks the passages, a 1,020,197-parameter neural selector can choose a source or abstain, and a human reviewer records the final decision. The JSON export preserves the source text, the model prediction, and the reviewer’s choice.

[Project overview and demo](docs/project-overview.md) · [Hosted app (invited viewers)](https://navikrtam.streamlit.app/) · [Research results](research/README.md) · [Release checks](https://github.com/SLRICHRIS/navikrtam/actions/workflows/release-checks.yml)

## See one review

A synthetic museum inventory asks which cabinet holds the blue lantern lens. The retriever ranked source 2 first. The reviewer found cabinet **C-14** in that passage and selected it. The neural selector abstained. Open the exported JSON to see both decisions and the passages behind them. [Actual review export](docs/example-review.json)

![The running app shows source 2 with cabinet C-14, the reviewer’s selection of source 2 and the model’s abstention.](docs/review-workflow.png)

## Run locally

With Git and Python 3.12, use a fresh Python environment and run the following commands. The checkout includes the CPU model weights.

```sh
git clone https://github.com/SLRICHRIS/navikrtam.git
cd navikrtam
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Choose a built-in example or open **Retrieve from a full article** and paste blank-line-separated passages in their original order. Rank them, inspect the text, then select a source or **Insufficient evidence** and download the review.

For the selector CLI, install the package from the repository root and try both examples.

```sh
python -m pip install .
python -m ncm_sd_rag --input examples/wimbledon.json
python -m ncm_sd_rag --input examples/request.json
```

The Wimbledon example returns `decision: selected` with source ID `"0"`. The second returns `decision: abstain` with a null source ID. Each input contains a question and up to five candidates with unique string IDs and passage text. [Example inputs and attribution](examples/README.md)

## What the evaluations show

| Task | Measured result |
|---|---|
| Rank evidence in a supplied Wikipedia article | On 1,000 questions, the reference ranked first for **77.9% with BM25**, **74.1% with the retriever retrained without explicit position**, and **58.0% with the deployed retriever**. [Replication and protocol](research/position_replication.md) |
| Find annotated contract clauses | On 1,244 answerable queries across 102 contracts, top-five clause-midpoint hits averaged **73.1% with the deployed retriever** and **61.8% with BM25**. BM25 led in an exploratory subset that excluded four metadata categories. [Contract study](research/cuad_transfer.md) |
| Recognize when the supplied text supports an answer | On 700 matched question pairs, selector concordance was **52.9%** (95% interval **49.4–56.3%**). A reviewer still needs to inspect the passages. [Answerability study](research/answerability.md) |

## Verify the implementation

After installing the app dependencies, run the same unit and Streamlit runtime suite used in CI.

```sh
python -m pip check
python -m unittest discover -s tests -p "test_*.py" -v
```

Pull requests also build and install the wheel, check both CLI examples outside the checkout, and run Chromium through ranking, human review, and JSON download. The scheduled signed-out check exercises the hosted access page. [Release workflow](.github/workflows/release-checks.yml) · [Browser workflow](.github/workflows/live-review.yml) · [Operating and recovery procedures](ops/reliability.md)

The [application](streamlit_app.py) calls the [article retriever](pool_retrieval.py) and [neural selector](ncm_sd_rag/selector.py). The [model release record](SELECTOR_RELEASE.md) documents training, checkpoint provenance and the separate source bundle. The [blinded reviewer study](research/reviewer_study/README.md) specifies how to measure reviewer speed and unsupported acceptance.

Original model code and weights are distributed under Apache-2.0 to the extent of the contributors’ rights. Dataset text and example passages retain their respective terms. [License](LICENSE) · [Attributions](NOTICE)
