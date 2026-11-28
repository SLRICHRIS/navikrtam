"""Online passage selection using the release's trained weights."""
import json
from pathlib import Path
from time import perf_counter

import streamlit as st

from ncm_sd_rag import MODEL_ID, MODEL_NAME, Selector
from service.metrics import RankMetrics
from review_ranker import review_order


EXAMPLES = Path(__file__).resolve().parent / "examples"
WIMBLEDON = "Wimbledon singles"
HIGH_CASTLE = "The Man in the High Castle"
BLANK = "Start blank"
EXAMPLE_FILES = {WIMBLEDON: "wimbledon.json", HIGH_CASTLE: "request.json"}


@st.cache_resource
def get_selector():
    return Selector.load()


@st.cache_resource
def get_metrics():
    return RankMetrics()


def clear_result():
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


def rank():
    state = st.session_state
    clear_result()
    metrics = get_metrics()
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
    except Exception:
        state["issue"] = "The model could not score this request. Try again or contact the app operator."
    finally:
        metrics.observe(status, decision, perf_counter() - started)


def show_inputs():
    st.subheader("Rank passages")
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
    st.subheader("Selection")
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
        st.subheader("Passages for review")
        order = st.radio("Review order", ["Retriever", "Experimental reranker"], horizontal=True)
        ranked = sources if order == "Retriever" else st.session_state["review_ranking"]
        first = ranked[0]
        st.caption("First passage in the chosen order. Check the text before using it as evidence.")
        st.text(first["title"] or first["id"])
        st.text(first["text"])
        st.table([{"Rank": i, "Source": item["id"]} for i, item in enumerate(ranked, 1)])
    st.subheader("Neural selector decision")
    selected = result["decision"] == "selected"
    if selected:
        st.success("Source selected")
        st.text(result["selected_id"])
    else:
        st.info("The model abstained.")
    rows = [{"Outcome": row["id"], "Probability": f"{row['probability']:.2%}"}
            for row in result["candidates"]]
    rows.append({"Outcome": "Abstain (model)", "Probability": f"{result['null_probability']:.2%}"})
    st.dataframe(rows, hide_index=True)
    st.caption(f"Best passage versus abstention score: {result['confidence']:.4f}. "
               f"The selection threshold is {result['threshold']:.2f}. "
               "Use the score to compare those two outcomes. Factual accuracy needs independent evidence.")
    with st.expander("Prediction JSON"):
        st.json(result)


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
            st.caption(f"Model ID: {MODEL_ID}")
        with st.expander("Process metrics"):
            st.caption("Aggregate submissions, errors, decisions and latency since this Streamlit "
                       "process started. Replicas and the separate HTTP service keep their own counters.")
            metrics = get_metrics()
            counts = metrics.summary()
            mean = counts["mean_latency_seconds"]
            st.table([{"Measure": label, "Value": str(value)} for label, value in (
                ("Submissions", counts["requests"]), ("Errors", counts["errors"]),
                ("Selected", counts["selected"]), ("Abstained", counts["abstained"]),
                ("Mean latency", "—" if mean is None else f"{mean * 1000:.1f} ms"),
            )])
            exposition = metrics.render()
            st.download_button("Download Prometheus metrics", data=exposition,
                               file_name="navikrtam-streamlit.prom", mime="text/plain")
            st.code(exposition, language="text")


if __name__ == "__main__":
    main()
