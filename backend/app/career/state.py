"""State for the Career Companion graph.

CareerState is the graph's State. It holds JSON-serializable data only: no
clients, functions, connections or API keys. The model id and the key come
from the runtime context, never from State.

The Pydantic models validate data before a node puts it into State; State
itself stores their plain-dict form (model.model_dump()).

Never rename or remove a key in CareerState. Add a key only when asked.
"""
import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field

Level = Literal["beginner", "intermediate", "advanced"]
_LEVEL_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}


class Skill(BaseModel):
    name: str
    level: Level


class UserProfile(BaseModel):
    name: str
    current_role: str = ""
    years_experience: int = Field(default=0, ge=0, le=60)
    skills: list[Skill] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    target_role: str = ""

    def normalized(self) -> "UserProfile":
        """Return a copy with skills and interests lowercased, deduped and sorted.

        Names are also trimmed. When a skill appears more than once, the
        highest level is kept.
        """
        best: dict[str, Skill] = {}
        for skill in self.skills:
            key = skill.name.strip().lower()
            if not key:
                continue
            kept = best.get(key)
            if kept is None or _LEVEL_RANK[skill.level] > _LEVEL_RANK[kept.level]:
                best[key] = Skill(name=key, level=skill.level)
        interests = sorted({i.strip().lower() for i in self.interests if i.strip()})
        return self.model_copy(
            update={"skills": [best[k] for k in sorted(best)], "interests": interests}
        )


class TargetRole(BaseModel):
    """A role the coach suggests. Used from Session 10; fields may grow then."""

    title: str
    required_skills: list[str] = Field(default_factory=list)


class CareerState(TypedDict, total=False):
    # Session 9: intake. Several nodes and turns add to these, so they use a reducer.
    resume_text: Annotated[list[str], operator.add]
    intake_answers: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]
    pending_question: str | None
    intake_path: str | None
    profile: dict  # UserProfile.model_dump()

    # Later sessions.
    target_roles: list[dict]  # TargetRole.model_dump() items
    resume_draft: str
    ats_score: float
    revision_count: int
    interview_scorecard: dict
