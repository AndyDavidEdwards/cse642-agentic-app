"""Tests for app/career/state.py. Offline: no API key, no network."""
import json
import operator
import typing

import pytest
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.career.state import CareerState, Skill, TargetRole, UserProfile


def test_skill_level_must_be_known():
    assert Skill(name="python", level="advanced").level == "advanced"
    with pytest.raises(ValidationError):
        Skill(name="python", level="expert")


@pytest.mark.parametrize("years", [-1, 61])
def test_years_experience_is_0_to_60(years):
    with pytest.raises(ValidationError):
        UserProfile(name="Ada", years_experience=years)


def test_years_experience_bounds_are_allowed():
    assert UserProfile(name="Ada", years_experience=0).years_experience == 0
    assert UserProfile(name="Ada", years_experience=60).years_experience == 60


def test_normalized_lowercases_dedupes_and_sorts():
    profile = UserProfile(
        name="Ada",
        skills=[
            Skill(name="SQL", level="beginner"),
            Skill(name=" Python ", level="intermediate"),
            Skill(name="sql", level="advanced"),
        ],
        interests=["Robotics", "AI", "ai ", "robotics"],
    )
    clean = profile.normalized()
    assert [(s.name, s.level) for s in clean.skills] == [
        ("python", "intermediate"),
        ("sql", "advanced"),  # the higher level of the duplicates wins
    ]
    assert clean.interests == ["ai", "robotics"]
    assert profile.interests[0] == "Robotics"  # the original is unchanged


def test_target_role_defaults():
    assert TargetRole(title="ML Engineer").required_skills == []


def test_career_state_has_exactly_the_agreed_keys():
    assert set(typing.get_type_hints(CareerState)) == {
        "resume_text",
        "intake_answers",
        "errors",
        "pending_question",
        "intake_path",
        "profile",
        "target_roles",
        "resume_draft",
        "ats_score",
        "revision_count",
        "interview_scorecard",
    }


@pytest.mark.parametrize("key", ["resume_text", "intake_answers", "errors"])
def test_list_keys_use_operator_add(key):
    hint = typing.get_type_hints(CareerState, include_extras=True)[key]
    assert typing.get_origin(hint) is typing.Annotated
    assert operator.add in hint.__metadata__


def test_reducer_keeps_writes_from_two_nodes():
    def first(state: CareerState) -> dict:
        return {"errors": ["first"]}

    def second(state: CareerState) -> dict:
        return {"errors": ["second"]}

    graph = StateGraph(CareerState)
    graph.add_node("first", first)
    graph.add_node("second", second)
    graph.add_edge(START, "first")
    graph.add_edge("first", "second")
    graph.add_edge("second", END)

    result = graph.compile().invoke({"errors": []})
    assert result["errors"] == ["first", "second"]


def test_state_with_a_profile_is_json_serializable():
    profile = UserProfile(name="Ada", skills=[Skill(name="python", level="advanced")])
    state: CareerState = {
        "resume_text": ["Ada, data analyst"],
        "intake_answers": [{"question": "Target role?", "answer": "ML engineer"}],
        "errors": [],
        "pending_question": None,
        "intake_path": "resume",
        "profile": profile.normalized().model_dump(),
        "target_roles": [TargetRole(title="ML Engineer").model_dump()],
        "resume_draft": "",
        "ats_score": 0.0,
        "revision_count": 0,
        "interview_scorecard": {},
    }
    assert json.loads(json.dumps(state)) == state
