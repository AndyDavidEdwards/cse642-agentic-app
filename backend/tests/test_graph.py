"""Tests for app/career/graph.py. Offline model: no key, no network."""
import copy

import pytest

from app.career.graph import (
    INTAKE_QUESTIONS,
    ask_next_question,
    compile_with_memory,
    graph,
    route_intake,
    validate_profile,
)
from app.career.llm import CoachContext

OFFLINE = CoachContext(model="offline")
FAKE_KEY = "sk-or-v1-leak-canary-0123456789"

ALL_ANSWERS = {
    "Name": "Ada Lovelace",
    "Current role": "Data analyst",
    "Years experience": "7 years",
    "Skills": "Python (advanced), SQL, python, Excel (intermediate)",
    "Interests": "Machine learning, Teaching, machine learning",
    "Target role": "ML engineer",
}


def answer(label: str) -> dict:
    return {"label": label, "answer": ALL_ANSWERS[label]}


# --- router ---


@pytest.mark.parametrize(
    "state, expected",
    [
        ({"resume_text": ["Name: Ada"]}, "extract_from_resume"),
        ({"resume_text": ["  "]}, "ask_next_question"),
        ({}, "ask_next_question"),
        ({"intake_answers": [answer("Name")]}, "ask_next_question"),
        ({"intake_answers": [answer(label) for label, _ in INTAKE_QUESTIONS]}, "extract_from_conversation"),
    ],
)
def test_route_intake_picks_the_next_node(state, expected):
    before = copy.deepcopy(state)
    assert route_intake(state) == expected
    assert state == before  # the router changes nothing


def test_resume_wins_over_missing_answers():
    assert route_intake({"resume_text": ["Name: Ada"], "intake_answers": []}) == "extract_from_resume"


# --- nodes return only what they change ---


def test_ask_next_question_sets_only_pending_question():
    result = ask_next_question({"intake_answers": [answer("Name")]})
    assert result == {"pending_question": INTAKE_QUESTIONS[1][1]}


def test_validate_profile_bad_data_gives_empty_profile_and_one_error():
    result = validate_profile({"profile": {"current_role": "Analyst", "years_experience": 99}})
    assert result["profile"] == {}
    assert len(result["errors"]) == 1
    assert "name" in result["errors"][0] and "years_experience" in result["errors"][0]


# --- whole graph, offline model ---


def test_conversation_intake_over_several_turns():
    app = compile_with_memory()
    config = {"configurable": {"thread_id": "t1"}}

    state = app.invoke({}, config, context=OFFLINE)
    assert state["pending_question"] == INTAKE_QUESTIONS[0][1]

    for i, (label, _) in enumerate(INTAKE_QUESTIONS):
        state = app.invoke({"intake_answers": [answer(label)]}, config, context=OFFLINE)
        if i < len(INTAKE_QUESTIONS) - 1:
            assert state["pending_question"] == INTAKE_QUESTIONS[i + 1][1]
            assert "profile" not in state

    assert len(state["intake_answers"]) == 6  # kept across turns by operator.add
    assert state["profile"] == {
        "name": "Ada Lovelace",
        "current_role": "Data analyst",
        "years_experience": 7,
        "skills": [
            {"name": "excel", "level": "intermediate"},
            {"name": "python", "level": "advanced"},
            {"name": "sql", "level": "beginner"},
        ],
        "interests": ["machine learning", "teaching"],
        "target_role": "ML engineer",
    }
    assert not state.get("errors")


def test_resume_intake_in_one_turn():
    resume = "\n".join(f"{label}: {value}" for label, value in ALL_ANSWERS.items())
    state = graph.invoke({"resume_text": [resume]}, context=OFFLINE)
    assert state["profile"]["name"] == "Ada Lovelace"
    assert state["profile"]["years_experience"] == 7
    assert "pending_question" not in state


def test_resume_without_a_name_reports_one_error():
    state = graph.invoke({"resume_text": ["Current role: Analyst"]}, context=OFFLINE)
    assert state["profile"] == {}
    assert len(state["errors"]) == 1


def test_key_is_never_saved_in_checkpoints():
    app = compile_with_memory()
    config = {"configurable": {"thread_id": "leak"}}
    ctx = CoachContext(model="offline", openrouter_api_key=FAKE_KEY)

    app.invoke({}, config, context=ctx)
    for label, _ in INTAKE_QUESTIONS:
        app.invoke({"intake_answers": [answer(label)]}, config, context=ctx)

    saver = app.checkpointer
    saved = repr(
        (
            list(saver.list(config)),
            app.get_state(config),
            dict(getattr(saver, "storage", {})),
            dict(getattr(saver, "writes", {})),
            dict(getattr(saver, "blobs", {})),
        )
    )
    assert FAKE_KEY not in saved
    assert "openrouter_api_key" not in saved
