"""Intake tests on the offline model: no key, no network.

Uses tests/fixtures/resume_label_value.txt, a resume in "Label: value" form.
"""
import uuid

from app.career.graph import INTAKE_QUESTIONS, compile_with_memory, graph
from app.career.llm import CoachContext
from app.career.state import UserProfile

OFFLINE = CoachContext(model="offline")
FAKE_KEY = "sk-or-v1-0000-fake-key-for-tests-only"


def new_thread() -> dict:
    return {"configurable": {"thread_id": str(uuid.uuid4())}}


def run_interview(app, config, answers: dict[str, str], ctx: CoachContext = OFFLINE):
    """Answer every question the graph asks; return (final state, questions asked)."""
    asked = []
    pending = {}
    for _ in range(len(INTAKE_QUESTIONS) + 2):  # exit: never more turns than questions
        for update in app.stream(pending, config, context=ctx, stream_mode="updates"):
            if "ask_next_question" in update:
                asked.append(update["ask_next_question"]["pending_question"])
        state = app.get_state(config).values
        if "profile" in state:
            return state, asked
        label = next(label for label, q in INTAKE_QUESTIONS if q == asked[-1])
        pending = {"intake_answers": [{"label": label, "answer": answers[label]}]}
    raise AssertionError("the interview never finished")


def everything_saved(app, config) -> str:
    """Every checkpoint, write and blob the saver holds for this thread, as text."""
    saver = app.checkpointer
    return repr(
        (
            list(saver.list(config)),
            dict(getattr(saver, "storage", {})),
            dict(getattr(saver, "writes", {})),
            dict(getattr(saver, "blobs", {})),
        )
    )


def test_resume_path_gives_a_valid_profile(resume_text):
    state = graph.invoke({"resume_text": [resume_text]}, context=OFFLINE)

    assert not state.get("errors")
    assert state["intake_path"] == "resume"
    profile = UserProfile.model_validate(state["profile"])  # raises if invalid
    assert profile.name == "Jamie Rivers"
    assert profile.years_experience == 6
    assert [(s.name, s.level) for s in profile.skills] == [
        ("python", "advanced"),
        ("sql", "intermediate"),
        ("tableau", "beginner"),
    ]
    assert profile.interests == ["machine learning", "mentoring"]
    assert profile == profile.normalized()


def test_interview_asks_every_question_once(resume_answers):
    app = compile_with_memory()
    _, asked = run_interview(app, new_thread(), resume_answers)
    assert asked == [question for _, question in INTAKE_QUESTIONS]


def test_both_paths_give_an_identical_profile(resume_text, resume_answers):
    from_resume = graph.invoke({"resume_text": [resume_text]}, context=OFFLINE)["profile"]
    from_interview, _ = run_interview(compile_with_memory(), new_thread(), resume_answers)
    assert from_interview["profile"] == from_resume
    assert from_interview["intake_path"] == "conversation"


def test_answers_are_appended_by_the_reducer(resume_answers):
    app = compile_with_memory()
    config = new_thread()
    state, _ = run_interview(app, config, resume_answers)

    # Each turn sent one answer; operator.add kept all of them, in order.
    assert [a["label"] for a in state["intake_answers"]] == [label for label, _ in INTAKE_QUESTIONS]

    # Re-sending one answer adds to the list instead of replacing it.
    app.invoke({"intake_answers": [{"label": "Name", "answer": "J. Rivers"}]}, config, context=OFFLINE)
    after = app.get_state(config).values["intake_answers"]
    assert len(after) == len(INTAKE_QUESTIONS) + 1
    assert after[-1]["answer"] == "J. Rivers"


def test_no_checkpoint_contains_the_key_when_it_travels_in_context(resume_answers, resume_text):
    ctx = CoachContext(model="offline", openrouter_api_key=FAKE_KEY)
    app = compile_with_memory()

    interview = new_thread()
    run_interview(app, interview, resume_answers, ctx)
    resume = new_thread()
    app.invoke({"resume_text": [resume_text]}, resume, context=ctx)

    for config in (interview, resume):
        assert "sk-or-" not in everything_saved(app, config)


def test_a_key_in_configurable_does_show_up_in_the_checkpoint():
    """Why the key must never go in config["configurable"]: it gets saved."""
    app = compile_with_memory()
    config = new_thread()
    config["configurable"]["openrouter_api_key"] = FAKE_KEY

    app.invoke({}, config, context=OFFLINE)

    assert FAKE_KEY in everything_saved(app, config)


def test_resume_with_no_labels_gives_an_error_not_a_crash():
    text = "Jamie Rivers is a data analyst who wants to move into machine learning."
    state = graph.invoke({"resume_text": [text]}, context=OFFLINE)
    assert state["profile"] == {}
    assert len(state["errors"]) == 1
