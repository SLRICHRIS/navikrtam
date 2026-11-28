"""Run a timed passage review in one Streamlit session."""
import json
import math
import time

import streamlit as st

from research.reviewer_study.design import DEADLINE_MS, load_assignment


TIME_LIMIT_SECONDS = DEADLINE_MS / 1000
SESSION = "reviewer_study_session"


def begin_session():
    state = st.session_state
    if not state.get("study_consent", False):
        return
    try:
        assignment = load_assignment(state["study_token"].strip())
    except ValueError:
        state["study_error"] = "This token was not recognized. Check it with your coordinator."
        return
    state["study_token"] = ""
    state.pop("study_error", None)
    state[SESSION] = {
        "assignment": assignment,
        "records": [],
        "started": None,
        "withdrawn": False,
    }


def begin_trial(index):
    session = st.session_state[SESSION]
    if session["started"] is None and len(session["records"]) == index and not session["withdrawn"]:
        session["started"] = time.monotonic()


def record_response(index, choice=None):
    session = st.session_state[SESSION]
    if session["started"] is None or len(session["records"]) != index or session["withdrawn"]:
        return False
    trial = session["assignment"]["trials"][index]
    elapsed = time.monotonic() - session["started"]
    passages = trial["passages"]
    if elapsed >= TIME_LIMIT_SECONDS:
        outcome = "timeout"
        elapsed_ms = DEADLINE_MS
        passage_id = None
    else:
        if type(choice) is not int or not 0 <= choice <= len(passages):
            return False
        elapsed_ms = int(elapsed * 1000)
        outcome = "insufficient" if choice == len(passages) else "selected"
        passage_id = None if choice == len(passages) else passages[choice]["id"]
    session["records"].append({
        "case_id": trial["case_id"],
        "choice": passage_id,
        "elapsed_ms": elapsed_ms,
        "outcome": outcome,
    })
    session["started"] = None
    return True


def submit_response(index):
    # Streamlit runs callbacks before it renders the subsequent page.
    record_response(index, st.session_state.get(f"study_choice_{index}"))


def withdraw(index):
    session = st.session_state[SESSION]
    if len(session["records"]) != index:
        return
    # A trial that already exceeded its deadline retains its timeout.
    record_response(index)
    session["started"] = None
    session["withdrawn"] = True


@st.fragment(run_every=1)
def clock(index):
    session = st.session_state[SESSION]
    if len(session["records"]) != index or session["started"] is None:
        return
    remaining = max(0, math.ceil(TIME_LIMIT_SECONDS - (time.monotonic() - session["started"])))
    if remaining == 0:
        if record_response(index):
            st.rerun()
        return
    minutes, seconds = divmod(remaining, 60)
    st.caption(f"Time remaining  {minutes}:{seconds:02d}")


def show_consent():
    st.caption("Passages and questions adapted from SQuAD 2.0 by Pranav Rajpurkar, Robin Jia, "
               "Percy Liang, the SQuAD contributors and Wikipedia contributors. Each paragraph "
               "is split into five passages. [Dataset](https://rajpurkar.github.io/SQuAD-explorer/) · "
               "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)")
    st.write(
        "You are invited to read passages and choose which one supports an answer. "
        "Participation is voluntary. You can stop at any time. The study records your "
        "choices and response times under a participant code. "
        "After the session, you can download your file and return it privately to the coordinator."
    )
    st.write(
        "For each question, timing runs from Start question until you submit, up to three minutes. "
        "The full session takes up to 72 minutes plus any breaks you take between questions. "
        "Refreshing or closing this tab may erase your responses."
    )
    st.checkbox("I agree to participate.", key="study_consent")
    st.text_input("Participant token", type="password", key="study_token", max_chars=128)
    st.button(
        "Enter study", on_click=begin_session,
        disabled=not st.session_state["study_consent"] or not st.session_state["study_token"].strip(),
    )
    if st.session_state.get("study_error"):
        st.error(st.session_state["study_error"])


def show_download(session):
    assignment = session["assignment"]
    result = {
        key: assignment[key] for key in ("study_version", "reviewer_id", "allocation_slot", "provenance")
    }
    result["completed"] = not session["withdrawn"] and len(session["records"]) == len(assignment["trials"])
    result["trials"] = session["records"]
    if result["completed"]:
        st.subheader("Session complete")
        st.write("Download your response file and return it privately to your study coordinator.")
    else:
        st.subheader("You have withdrawn")
        st.write("You may download the responses you submitted. Returning the partial file is optional.")
    st.download_button(
        "Download my responses", json.dumps(result, ensure_ascii=False, indent=2),
        file_name="reviewer-session.json", mime="application/json", on_click="ignore",
    )


def main():
    st.set_page_config(page_title="Passage review study", layout="centered")
    st.title("Passage review study")
    session = st.session_state.get(SESSION)
    if session is None:
        show_consent()
        return
    assignment = session["assignment"]
    if assignment["provenance"] in {"pilot", "synthetic"}:
        st.info("Practice session. These responses are excluded from the human study analysis.")
    trials = assignment["trials"]
    index = len(session["records"])
    if session["withdrawn"] or index == len(trials):
        show_download(session)
        return
    st.subheader(f"Question {index + 1} of {len(trials)}")
    if session["started"] is None:
        st.write("Start when you are ready. You have three minutes to read and submit your choice.")
        st.button("Start question", on_click=begin_trial, args=(index,), type="primary")
    else:
        clock(index)
        trial = trials[index]
        st.write(
            "Read all the passages together for context. Choose the passage that best supports an answer, "
            "or select Insufficient evidence if none does. Use only the text shown."
        )
        st.text(trial["question"])
        for position, passage in enumerate(trial["passages"], 1):
            st.markdown(f"**Passage {position}**")
            st.text(passage["text"])
        count = len(trial["passages"])
        choice = st.radio(
            "Which passage supports the answer?", range(count + 1), index=None,
            format_func=lambda i: "Insufficient evidence" if i == count else f"Passage {i + 1}",
            key=f"study_choice_{index}",
        )
        st.button(
            "Submit response", key=f"study_submit_{index}", on_click=submit_response,
            args=(index,), disabled=choice is None, type="primary",
        )
    st.button("Withdraw from study", on_click=withdraw, args=(index,))


if __name__ == "__main__":
    main()
