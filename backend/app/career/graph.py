"""The Career Companion intake graph (Session 9).

One run = one turn:

    START --route_intake--+--> extract_from_resume       --> validate_profile --> END
                          +--> extract_from_conversation --> validate_profile --> END
                          +--> ask_next_question                              --> END

The caller sends answers as intake_answers items {"label": ..., "answer": ...},
where label is one of the INTAKE_QUESTIONS labels. With a checkpointer and a
thread_id, answers from earlier turns are kept (intake_answers uses operator.add).

The model id and key come from runtime.context (CoachContext), never from State.
"""
import re

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import ValidationError

from app.career.llm import CoachContext, complete_json
from app.career.state import CareerState, UserProfile

# (label, question). Each label, lowercased with spaces as underscores, is the
# UserProfile field it fills, so the offline model's "Label: value" output
# lines up with the profile.
INTAKE_QUESTIONS: list[tuple[str, str]] = [
    ("Name", "What is your name?"),
    ("Current role", "What is your current role?"),
    ("Years experience", "How many years of work experience do you have?"),
    ("Skills", "What are your main skills? Add a level if you like, e.g. Python (advanced), SQL."),
    ("Interests", "What kinds of work interest you?"),
    ("Target role", "What role are you aiming for next?"),
]

DEFAULT_SKILL_LEVEL = "beginner"
_LEVELS = ("beginner", "intermediate", "advanced")

EXTRACT_SYSTEM = (
    "You extract a career profile. Reply with one JSON object with exactly these keys: "
    '"name" (string), "current_role" (string), "years_experience" (integer 0-60), '
    '"skills" (list of {"name": string, "level": "beginner" | "intermediate" | "advanced"}), '
    '"interests" (list of strings), "target_role" (string). '
    "Use an empty string, 0 or an empty list when the text does not say."
)


def _answered_labels(state: CareerState) -> set[str]:
    return {a.get("label") for a in state.get("intake_answers", []) if a.get("answer")}


def _missing_questions(state: CareerState) -> list[tuple[str, str]]:
    answered = _answered_labels(state)
    return [(label, q) for label, q in INTAKE_QUESTIONS if label not in answered]


# --- router: picks the next node, changes nothing ---


def route_intake(state: CareerState) -> str:
    if any(text.strip() for text in state.get("resume_text", [])):
        return "extract_from_resume"
    if _missing_questions(state):
        return "ask_next_question"
    return "extract_from_conversation"


# --- nodes: each returns only the keys it changes ---


def ask_next_question(state: CareerState) -> dict:
    _, question = _missing_questions(state)[0]
    return {"pending_question": question}


def extract_from_resume(state: CareerState, runtime: Runtime[CoachContext]) -> dict:
    resume = "\n\n".join(state.get("resume_text", []))
    return {
        "profile": complete_json(runtime.context, EXTRACT_SYSTEM, resume),
        "intake_path": "resume",
    }


def extract_from_conversation(state: CareerState, runtime: Runtime[CoachContext]) -> dict:
    latest = {a["label"]: a["answer"] for a in state.get("intake_answers", []) if a.get("answer")}
    lines = "\n".join(f"{label}: {latest[label]}" for label, _ in INTAKE_QUESTIONS if label in latest)
    return {
        "profile": complete_json(runtime.context, EXTRACT_SYSTEM, lines),
        "intake_path": "conversation",
    }


def validate_profile(state: CareerState) -> dict:
    try:
        profile = UserProfile.model_validate(_coerce(state.get("profile") or {}))
    except ValidationError as e:
        fields = sorted({".".join(str(p) for p in err["loc"]) for err in e.errors()})
        return {"profile": {}, "errors": [f"Could not build a profile; check: {', '.join(fields)}."]}
    return {"profile": profile.normalized().model_dump()}


def _coerce(raw: dict) -> dict:
    """Turn loose model output (e.g. the offline model's strings) into UserProfile shape."""
    data = dict(raw)
    years = data.get("years_experience")
    if isinstance(years, str):
        found = re.search(r"\d+", years)
        data["years_experience"] = int(found.group()) if found else years
    if isinstance(data.get("interests"), str):
        data["interests"] = _split(data["interests"])
    if isinstance(data.get("skills"), str):
        data["skills"] = [_parse_skill(item) for item in _split(data["skills"])]
    return data


def _split(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;\n]", text) if part.strip()]


def _parse_skill(item: str) -> dict:
    """'Python (advanced)' -> {"name": "Python", "level": "advanced"}."""
    match = re.match(r"^(.*?)\s*\((\w+)\)\s*$", item)
    if match and match.group(2).lower() in _LEVELS:
        return {"name": match.group(1), "level": match.group(2).lower()}
    return {"name": item, "level": DEFAULT_SKILL_LEVEL}


# --- wiring ---


def build_graph() -> StateGraph:
    builder = StateGraph(CareerState, context_schema=CoachContext)
    builder.add_node("ask_next_question", ask_next_question)
    builder.add_node("extract_from_resume", extract_from_resume)
    builder.add_node("extract_from_conversation", extract_from_conversation)
    builder.add_node("validate_profile", validate_profile)

    builder.add_conditional_edges(
        START,
        route_intake,
        ["extract_from_resume", "ask_next_question", "extract_from_conversation"],
    )
    builder.add_edge("ask_next_question", END)
    builder.add_edge("extract_from_resume", "validate_profile")
    builder.add_edge("extract_from_conversation", "validate_profile")
    builder.add_edge("validate_profile", END)
    return builder


def compile_with_memory():
    """Compiled graph that remembers each thread_id's state in memory."""
    return build_graph().compile(checkpointer=InMemorySaver())


# For LangGraph Studio: Studio supplies its own checkpointer, so none is added here.
graph = build_graph().compile()
