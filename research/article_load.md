# Article inference under concurrent load

On one x86-64 Linux workspace, increasing the number of simultaneous clients from one to eight raised median per-run p95 from 9.45 ms to 76.36 ms. Median throughput stayed near 185 completed requests per second. Across 2,304 timed requests, every shortlist, model decision, selected source ID and review order matched the sequential reference.

| Clients | Timed requests across 3 runs | Median throughput, requests/s | Median per-run p50, ms | Median per-run p95, ms | Per-run p95 range, ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 768 | 185.44 | 4.70 | 9.45 | 9.42–9.53 |
| 4 | 768 | 191.33 | 19.61 | 32.18 | 31.79–38.16 |
| 8 | 768 | 184.29 | 38.84 | 76.36 | 70.59–78.67 |

## Workload

The driver selects 32 eligible articles from the Natural Questions reproduction test split by SHA-256 of question ID. Articles contained 4 to 106 candidate passages, with a median of 33.5. Each fresh process verifies the dataset digest, loads the deployed weights and processes each request once to warm the models and obtain reference outputs. At each client count it runs eight rounds over the same inputs. Clients issue their next request as soon as the preceding request completes. The driver stops on exceptions or output mismatches.

Each timed call includes the learned article retriever, the v0.1.2 neural selector and the review reranker. Timing begins at the client's call into Python and ends when its result is ready. The measurement excludes startup, input parsing, Streamlit callbacks, browser rendering, transport and JSON downloads. It uses a closed-loop workload without a separate arrival queue. Use the table for regression comparisons on equivalent hardware. A hosted concurrency limit or end-user latency objective needs measurements on the serving environment with its actual resource allocation, traffic mix and queueing.

## Reproduction

The measurement used serving source at commit 722e5d956a5e2ac6407054bc8d91811df2b6717f, Python 3.12.14, NumPy 2.3.5 and one BLAS thread. Use the release source bundle's pinned nq-observed.json.gz. From the repository root, run the command three times in separate processes. Each invocation prints the environment, throughput, latency and parity counts as JSON.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python tools/benchmark_article_load.py /path/to/nq-observed.json.gz
```
