"""Reviewed lesson data. Only approved scene variants may enter the renderer."""

import logging
import os
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict


class Scene(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    kind: str
    title: str
    takeaway: str
    narration: str


class Lesson(BaseModel):
    model_config = ConfigDict(frozen=True)
    query: str
    label: str
    scenes: tuple[Scene, ...]


def lesson(query, label, *rows):
    return Lesson(
        query=query,
        label=label,
        scenes=tuple(
            Scene(kind=k, title=t, takeaway=c, narration=n) for k, t, c, n in rows
        ),
    )


TOPICS = {
    "ph": lesson(
        "How does the pH scale work?",
        "THE pH SCALE",
        (
            "scale",
            "What does pH measure?",
            "Lower pH means more acidic.",
            "Why does lemon juice taste sour? Its acidity is one clue. The pH scale measures how acidic or basic a solution is.",
        ),
        (
            "neutral",
            "Where is neutral?",
            "At 25 °C, neutral water has a pH of 7.",
            "In water at twenty five degrees Celsius, seven is neutral. Below seven is acidic. Above seven is basic.",
        ),
        (
            "compare",
            "A single step changes a lot",
            "Equal volumes of dilute solutions",
            "Think of these dots as hydrogen ions. Compare equal volumes of two dilute solutions, one at pH four and another at pH three.",
        ),
        (
            "ratio",
            "One step means a factor of ten",
            "pH 3 has about 10 times the hydrogen ion concentration of pH 4.",
            "Dropping from four to three means about ten times as many hydrogen ions in the same volume. This is a logarithmic scale.",
        ),
        (
            "quiz",
            "What about two steps?",
            "Each step down multiplies hydrogen ion activity by ten.",
            "Go from pH five to three. That is ten times ten, or a hundred times the hydrogen ion activity.",
        ),
    ),
    "covalent": lesson(
        "Why do atoms form covalent bonds?",
        "COVALENT BONDS",
        (
            "apart",
            "Why do two atoms stick together?",
            "Each hydrogen atom brings one electron.",
            "Start with two hydrogen atoms far apart. Each has a positively charged nucleus and one negatively charged electron.",
        ),
        (
            "approach",
            "Both nuclei attract the electrons",
            "Attraction lowers the energy as the atoms approach.",
            "As they move closer, each electron is attracted to both nuclei. Over this range the energy of the system falls.",
        ),
        (
            "share",
            "A pair of shared electrons",
            "One shared pair forms a single covalent bond.",
            "The two electrons occupy a shared region around both nuclei. This shared pair forms a covalent bond.",
        ),
        (
            "energy",
            "Closer is not always better",
            "The lowest point marks the stable bond length.",
            "Push them too close and repulsion drives the energy back up. The lowest point on this curve marks the stable separation.",
        ),
        (
            "molecule",
            "A more stable molecule",
            "Breaking the bond requires energy.",
            "Once excess energy is released, the hydrogen molecule has lower energy than the separate atoms. Pulling them apart takes energy.",
        ),
    ),
    "bonding": lesson(
        "What is the difference between ionic and covalent bonding?",
        "TWO TYPES OF BONDING",
        (
            "intro",
            "Transfer or sharing?",
            "Follow the electrons to see the difference.",
            "What distinguishes an ionic bond from a covalent bond? Follow the electrons in two examples, sodium chloride and hydrogen.",
        ),
        (
            "transfer",
            "An electron changes hands",
            "Sodium loses one electron. Chlorine gains one.",
            "In a simple model of sodium chloride, sodium transfers an electron to chlorine. Sodium becomes positive, and chlorine becomes negative.",
        ),
        (
            "lattice",
            "Opposite charges attract",
            "Ionic bonds hold a repeating lattice together.",
            "The transfer creates ions. The ionic bond is the electrical attraction between oppositely charged ions in a repeating crystal lattice.",
        ),
        (
            "share",
            "Hydrogen shares a pair",
            "Both nuclei attract the same pair of electrons.",
            "In hydrogen, neither atom takes an electron away. Instead, the two nuclei attract a shared pair of electrons.",
        ),
        (
            "summary",
            "Two ways to hold atoms together",
            "Ionic attraction between ions  •  Covalent sharing between atoms",
            "Remember the difference. In sodium chloride, opposite charges attract. In hydrogen, a shared electron pair holds the atoms together.",
        ),
    ),
}


def normalize(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


INDEX = {normalize(v.query): k for k, v in TOPICS.items()}


def validate_plan(topic, scenes):
    original = TOPICS[topic].scenes
    if len(scenes) != len(original) or any(a != b for a, b in zip(scenes, original)):
        raise ValueError("Unapproved lesson content")
    return scenes


class Style(BaseModel):
    model_config = ConfigDict(extra="forbid")
    opening: Literal["question", "direct"]


def plan(topic, warnings):
    """Optional model chooses a vetted title. It never writes a scientific claim."""
    item = TOPICS[topic]
    scenes = validate_plan(topic, item.scenes)
    model = os.getenv("CHEM_OLLAMA")
    if not model:
        return scenes
    for _ in range(2):
        try:
            response = httpx.post(
                "http://127.0.0.1:11434/api/generate",
                timeout=6,
                trust_env=False,
                json={
                    "model": model,
                    "stream": False,
                    "think": False,
                    "format": Style.model_json_schema(),
                    "prompt": f"Choose a question or direct opening for a beginner lesson: {item.query}. Reply in JSON.",
                },
            )
            response.raise_for_status()
            style = Style.model_validate_json(response.json()["response"])
            if style.opening == "direct":
                title = {
                    "ph": "Acidity and the pH scale",
                    "covalent": "The energy of a bond",
                    "bonding": "Two kinds of attraction",
                }[topic]
                return (scenes[0].model_copy(update={"title": title}), *scenes[1:])
            return scenes
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            logging.warning("Planner unavailable or invalid")
    warnings.append("PLANNER_FALLBACK")
    return scenes
