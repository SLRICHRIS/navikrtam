"""Online passage selection using the release's trained weights."""
import json
import logging
import re
import subprocess
from pathlib import Path
from time import perf_counter

import streamlit as st

from ncm_sd_rag import MODEL_ID, MODEL_NAME, Selector
from service.metrics import RankMetrics
from review_ranker import review_order
from pool_retrieval import retrieve

LOGGER = logging.getLogger(__name__)


EXAMPLES = Path(__file__).resolve().parent / "examples"
WIMBLEDON = "Wimbledon singles"
HIGH_CASTLE = "The Man in the High Castle"
BLANK = "Start blank"
EXAMPLE_FILES = {WIMBLEDON: "wimbledon.json", HIGH_CASTLE: "request.json"}


def source_revision():
    # Community Cloud may update the checkout while the process stays alive.
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=EXAMPLES.parent, stderr=subprocess.DEVNULL, timeout=2, text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"
    return revision if re.fullmatch(r"[0-9a-f]{40}", revision) else "unavailable"


@st.cache_resource
def get_selector():
    return Selector.load()


@st.cache_resource
def _metrics_for_schema(schema_version):
    return RankMetrics()


def get_metrics():
    # Explicit arguments take part in Streamlit's resource cache key.
    return _metrics_for_schema(getattr(RankMetrics, "schema_version", 1))


def clear_result():
    for key in ("review_sources", "review_ranking", "review_choice", "review_order"):
        st.session_state.pop(key, None)
    st.session_state.pop("response", None)
    st.session_state.pop("issue", None)


def add_passage(candidate=None):
    candidate = candidate or {}
    state = st.session_state
    slot = state["next_slot"]
    state["next_slot"] += 1
    state["slots"] = [*state["slots"], slot]
    for field in ("id", "title", "text"):
        state[f"{field}_{slot}"] = candidate.get(field, "")
    clear_result()


def remove_passage(slot):
    state = st.session_state
    state["slots"] = [k for k in state["slots"] if k != slot]
    for field in ("id", "title", "text"):
        state.pop(f"{field}_{slot}", None)
    clear_result()


def load_case():
    state = st.session_state
    for slot in list(state.get("slots", [])):
        remove_passage(slot)
    state["slots"] = []
    state["next_slot"] = 0
    state.pop("pool_issue", None)
    case = state.get("case", WIMBLEDON)
    if case == BLANK:
        state["question"] = ""
        add_passage()
    else:
        request = json.loads((EXAMPLES / EXAMPLE_FILES[case]).read_bytes())
        state["question"] = request["question"]
        for item in request["candidates"]:
            add_passage(item)
    clear_result()


def rank(started=None):
    state = st.session_state
    clear_result()
    metrics = get_metrics()
    if started is None:
        started = perf_counter()
    status, decision = "500", None
    try:
        selector = get_selector()
        sources = [{field: state[f"{field}_{slot}"] for field in ("id", "title", "text")}
                   for slot in state["slots"]]
        try:
            response = selector.predict(state["question"], sources)
        except ValueError as exc:
            status = "422"
            state["issue"] = str(exc)
            return
        state["review_sources"] = sources
        state["review_ranking"] = review_order(state["question"], sources)
        state["response"] = response
        decision = response["decision"]
        status = "200"
    except Exception as exc:
        LOGGER.error("Passage scoring failed (%s)", type(exc).__name__)
        state["issue"] = "The model could not score this request. Try again or contact the app operator."
    finally:
        metrics.observe(status, decision, perf_counter() - started)


def load_article_pool():
    state = st.session_state
    started = perf_counter()
    clear_result()
    question = state["pool_question"].strip()
    text = state["pool_text"]
    title = state["pool_title"]
    error = None
    if len(text) > 500000 or len(state["pool_question"]) > 8192 or len(title) > 4096:
        error = "Article, question or title exceeds its character limit."
    else:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
        if not question or not 1 <= len(paragraphs) <= 400:
            error = "Enter a question and between 1 and 400 passages separated by blank lines."
        elif any(len(p) > 131072 for p in paragraphs):
            error = "Each passage must be at most 131072 characters."
    if error:
        state["pool_issue"] = error
        get_metrics().observe("422", None, perf_counter() - started)
        return
    passages = [{"id": str(i), "title": title, "text": p}
                for i, p in enumerate(paragraphs, 1)]
    try:
        top = retrieve(question, passages)
    except Exception as exc:
        LOGGER.error("Article retrieval failed (%s)", type(exc).__name__)
        state["pool_issue"] = "Article retrieval failed. Your input is available to retry."
        get_metrics().observe("500", None, perf_counter() - started)
        return
    for slot in list(state["slots"]):
        remove_passage(slot)
    state["case"] = BLANK
    state["question"] = question
    for passage in top:
        add_passage(passage)
    state.pop("pool_issue", None)
    rank(started=started)


def show_inputs():
    st.subheader("Rank passages")
    with st.expander("Retrieve from a full article"):
        st.caption("Paste passages from one English article in their original order. Source IDs are their original positions.")
        st.text_input("Article question", key="pool_question", max_chars=8192)
        st.text_input("Article title (optional)", key="pool_title", max_chars=4096)
        st.text_area("Article passages, separated by blank lines", key="pool_text", max_chars=500000)
        st.button("Retrieve and rank", on_click=load_article_pool)
        if "pool_issue" in st.session_state:
            st.error(st.session_state["pool_issue"])
    st.selectbox("Starting point", [WIMBLEDON, HIGH_CASTLE, BLANK], key="case",
                 on_change=load_case, help="Selecting a starting point replaces the current editor contents.")
    st.text_area("Question", key="question", max_chars=8192, height=80, on_change=clear_result)
    st.caption("Enter up to five passages in the order returned by your retriever.")
    for pos, slot in enumerate(st.session_state["slots"], 1):
        with st.expander(f"Passage {pos}", expanded=pos == 1):
            st.text_input("Source ID", key=f"id_{slot}", max_chars=256, on_change=clear_result)
            st.text_input("Title (optional)", key=f"title_{slot}", max_chars=4096, on_change=clear_result)
            st.text_area("Passage text", key=f"text_{slot}", max_chars=131072, height=120, on_change=clear_result)
            st.button("Remove passage", key=f"remove_{slot}", on_click=remove_passage, args=(slot,))
    st.button("Add passage", key="add", on_click=add_passage, disabled=len(st.session_state["slots"]) == 5)
    st.button("Rank passages", type="primary", key="rank", on_click=rank)
    case = st.session_state["case"]
    if case in EXAMPLE_FILES:
        revision = 802637301 if case == WIMBLEDON else 816091741
        st.caption("Example from [Google Natural Questions](https://ai.google.com/research/NaturalQuestions/dataset) "
                   f"and [Wikipedia contributors](https://en.wikipedia.org/w/index.php?oldid={revision}). "
                   "The example joins visible article tokens under "
                   "[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).")


def show_result():
    st.subheader("Evidence review")
    if "issue" in st.session_state:
        # Validation messages describe field rules and do not echo input text.
        st.error(st.session_state["issue"])
        return
    result = st.session_state.get("response")
    if result is None:
        st.caption("Run the model to see its decision and passage scores.")
        return
    sources = st.session_state["review_sources"]
    if sources:
        order = st.radio("Review order", ["Retriever", "Experimental reranker"], horizontal=True, key="review_order")
        ranked = sources if order == "Retriever" else st.session_state["review_ranking"]
        for position, passage in enumerate(ranked, 1):
            with st.expander(f"{position}. Source {passage['id']}", expanded=position == 1):
                if passage["title"]:
                    st.text(passage["title"])
                st.text(passage["text"])
        labels = ["Review pending", "Insufficient evidence"] + [f"Source {p['id']}" for p in sources]
        choice = st.selectbox("Which source supports the answer?", labels, key="review_choice")
        if choice != labels[0]:
            selected_id = None if choice == labels[1] else sources[labels.index(choice)-2]["id"]
            record = {
                "question": st.session_state["question"],
                "model_id": result["model_id"],
                "review_order": [p["id"] for p in ranked],
                "passages": sources,
                "reviewer_decision": "insufficient_evidence" if selected_id is None else "source_selected",
                "reviewer_source_id": selected_id,
                "model_prediction": result,
            }
            st.download_button("Download reviewed evidence", data=json.dumps(record, ensure_ascii=False, indent=2),
                               file_name="navikrtam-review.json", mime="application/json")
    st.subheader("Experimental model decision")
    if result["decision"] == "selected":
        st.text(f"Model suggestion: source {result['selected_id']}")
    else:
        st.info("The model abstained.")
    st.caption("On the full-article test, 2 of 15 model suggestions matched the annotated source.")
    rows = [{"Outcome": row["id"], "Probability": f"{row['probability']:.2%}"}
            for row in result["candidates"]]
    rows.append({"Outcome": "Abstain (model)", "Probability": f"{result['null_probability']:.2%}"})
    st.dataframe(rows, hide_index=True)
    st.caption(f"Best passage versus abstention score: {result['confidence']:.4f}. "
               f"The selection threshold is {result['threshold']:.2f}. "
               "Use the score to compare those two outcomes. Factual accuracy needs independent evidence.")
    with st.expander("Prediction JSON"):
        st.json(result)


def show_metric_counts(metrics, counts):
    mean = counts["mean_latency_seconds"]
    rows = [
        ("Submissions", counts["requests"]), ("Selected", counts["selected"]),
        ("Abstained", counts["abstained"]),
        ("Mean latency (all submissions)", "—" if mean is None else f"{mean * 1000:.1f} ms"),
    ]
    required = {"client_errors", "service_failures", "eligible", "availability", "success_p95_upper_seconds"}
    if required.issubset(counts):
        availability = counts["availability"]
        p95 = counts["success_p95_upper_seconds"]
        p95_text = "No successful submissions"
        if p95 == float("inf"):
            p95_text = f"> {metrics.bounds[-1]} s"
        elif p95 is not None:
            p95_text = f"≤ {p95 * 1000:g} ms"
        rows.extend([
            ("Client errors (4xx)", counts["client_errors"]), ("Service failures", counts["service_failures"]),
            ("Eligible submissions", counts["eligible"]),
            ("Availability", "No eligible submissions" if availability is None else f"{availability:.2%}"),
            ("Successful p95 latency (bucket bound)", p95_text),
        ])
        st.caption("Availability is completed successful submissions divided by all submissions "
                   "except client errors. A successful abstention counts as available. "
                   "The latency bound is the histogram bucket containing the 95th percentile.")
    else:
        rows.append(("Errors (all unsuccessful submissions)", counts["errors"]))
        st.caption("This worker still uses the older metrics format. Availability and successful-request "
                   "p95 will appear after the updated collector loads.")
    st.table([{"Measure": label, "Value": str(value)} for label, value in rows])


def main():
    st.set_page_config(page_title=f"{MODEL_NAME} · Passage selection", layout="wide")
    if "slots" not in st.session_state:
        load_case()
    st.title(MODEL_NAME)
    st.caption("NCM + SD-RAG · 1,020,197 parameters · Shadow evaluation")
    left, right = st.columns([1.3, 1])
    with left:
        show_inputs()
    with right:
        show_result()
        with st.expander("Model evaluation"):
            st.write("On 46 regulatory questions with a retrieved shortlist, the model ranked a cited "
                     "provision first 16 times. Lexical retrieval did so 31 times. At its release "
                     "threshold, the model abstained on all 47 publisher questions.")
            st.write("Natural Questions, correct first passage among 88 answerable test questions: "
                     "retriever 28, experimental pairwise reranker 27, neural selector 22 before abstention. "
                     "On 95 answerable validation questions the reranker scored 27 versus 22 for retrieval.")
            st.write("Full-article retrieval on 88 answerable Natural Questions test queries: "
                     "the learned retriever placed a gold passage in the top five for 74, versus 60 for BM25. "
                     "It ranked a gold passage first for 36, versus 28. These measures precede neural selection.")
            st.write("Across all 189 test questions, the neural selector accepted 15 learned shortlists "
                     "and chose a correct passage twice. With BM25 it chose correctly 3 times in 18 selections. "
                     "Use the shortlist for human review.")
            st.caption(f"Model ID: {MODEL_ID}")
        with st.expander("Process metrics"):
            st.caption(f"Source revision: {source_revision()}")
            st.caption("Aggregate submissions, errors, decisions and latency since this worker’s "
                       "current metrics collector started. Replicas and the separate HTTP service keep their own counters.")
            metrics = get_metrics()
            counts = metrics.summary()
            show_metric_counts(metrics, counts)
            exposition = metrics.render()
            st.download_button("Download Prometheus metrics", data=exposition,
                               file_name="navikrtam-streamlit.prom", mime="text/plain")
            st.code(exposition, language="text")


if __name__ == "__main__":
    ranking = st.Page(main, title="Rank passages", default=True)
    study = st.Page("pages/1_Reviewer_study.py", title="Passage review study", url_path="Reviewer_study")
    selected_page = st.navigation([ranking, study])
    if selected_page.url_path == ranking.url_path and st.query_params.get("study") == "reviewer":
        st.switch_page(study)
    selected_page.run()
