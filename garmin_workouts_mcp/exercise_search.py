"""Search the strength exercise whitelist by name (English or French), category, muscle or equipment."""
from __future__ import annotations

import csv
import json
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any

from .strength_workout import _resolve_exercise_csv_path

DEFAULT_METADATA_PATH = Path(__file__).resolve().parent / "data" / "garmin_exercise_metadata.json"
BODYWEIGHT = "BODYWEIGHT"
FUZZY_WORD_CUTOFF = 0.7

# French (and common English) words for Garmin muscle keys, written without accents.
MUSCLE_ALIASES = {
    "abdos": "ABS", "abdominaux": "ABS", "abs": "ABS",
    "obliques": "OBLIQUES",
    "lombaires": "LOWER_BACK", "bas du dos": "LOWER_BACK", "lower back": "LOWER_BACK",
    "fessiers": "GLUTES", "fesses": "GLUTES", "glutes": "GLUTES",
    "ischios": "HAMSTRINGS", "ischio-jambiers": "HAMSTRINGS", "ischio jambiers": "HAMSTRINGS",
    "hanches": "HIPS", "mollets": "CALVES",
    "abducteurs": "ABDUCTORS", "adducteurs": "ADDUCTORS",
    "epaules": "SHOULDERS", "deltoides": "SHOULDERS",
    "trapezes": "TRAPS", "pectoraux": "CHEST", "pecs": "CHEST",
    "quadriceps": "QUADS", "dorsaux": "LATS", "grand dorsal": "LATS",
    "avant-bras": "FOREARM", "avant bras": "FOREARM", "forearms": "FOREARM",
}

EQUIPMENT_ALIASES = {
    "haltere": "DUMBBELL", "halteres": "DUMBBELL", "dumbbells": "DUMBBELL",
    "barre": "BARBELL", "barre ez": "EZ_BAR", "ez bar": "EZ_BAR",
    "elastique": "BAND", "elastiques": "BAND", "bande": "BAND",
    "poulie": "CABLE_MACHINE", "cable": "CABLE_MACHINE", "cables": "CABLE_MACHINE",
    "smith": "SMITH_MACHINE", "banc": "BENCH", "kettlebells": "KETTLEBELL",
    "barre de traction": "PULLUP_BAR", "anneaux": "RINGS", "ballon suisse": "SWISS_BALL",
    "medecine ball": "MEDICINE_BALL", "rouleau": "FOAM_ROLLER", "tapis": "MAT", "disque": "PLATE",
    "poids du corps": BODYWEIGHT, "aucun": BODYWEIGHT, "none": BODYWEIGHT, "bodyweight": BODYWEIGHT,
}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())


def _singular(word: str) -> str:
    if len(word) > 3 and word[-1] in "sx" and not word.endswith("ss"):
        return word[:-1]
    return word


def _match_form(text: str) -> str:
    """Normalized text with a light plural folding (pompes -> pompe, curls -> curl)."""
    return " ".join(_singular(word) for word in _normalize(text).split())


@dataclass
class ExerciseIndex:
    rows: list[dict[str, Any]]
    muscles: set[str] = field(default_factory=set)
    equipment: set[str] = field(default_factory=set)


@lru_cache(maxsize=4)
def load_exercise_index(csv_path: str | None = None, metadata_path: str | None = None) -> ExerciseIndex:
    """Exercises from the whitelist CSV, with muscles and equipment when the metadata snapshot knows them."""
    metadata_file = Path(metadata_path) if metadata_path else DEFAULT_METADATA_PATH
    metadata: dict[str, Any] = {}
    if metadata_file.is_file():
        metadata = json.loads(metadata_file.read_text(encoding="utf-8")).get("exercises", {})

    rows: list[dict[str, Any]] = []
    with open(_resolve_exercise_csv_path(csv_path), encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            category, name = row["category"].strip(), row["exerciseName"].strip()
            meta = metadata.get(f"{category}/{name}")
            result = {
                "category": category,
                "exerciseName": name,
                "name_en": row.get("name_en", ""),
                "name_fr": row.get("name_fr", ""),
                "primaryMuscles": meta["primaryMuscles"] if meta else None,
                "secondaryMuscles": meta["secondaryMuscles"] if meta else None,
                "equipment": meta["equipment"] if meta else None,
            }
            names = [_match_form(result["name_en"]), _match_form(result["name_fr"]), _match_form(name)]
            haystack = " ".join([*names, _match_form(category)])
            rows.append({"result": result, "names": names, "haystack": haystack, "words": set(haystack.split())})

    muscles = {m for meta in metadata.values() for m in meta["primaryMuscles"] + meta["secondaryMuscles"]}
    equipment = {e for meta in metadata.values() for e in meta["equipment"]} | {BODYWEIGHT}
    return ExerciseIndex(rows=rows, muscles=muscles, equipment=equipment)


def _resolve_filter(value: str, aliases: dict[str, str], valid: set[str], label: str) -> str:
    normalized = _normalize(value)
    key = aliases.get(normalized) or normalized.replace(" ", "_").upper()
    if key not in valid:
        raise ValueError(f"Unknown {label} '{value}'. Valid values: {', '.join(sorted(valid))}.")
    return key


def _match_score(row: dict[str, Any], tokens: list[str]) -> tuple[float, bool] | None:
    """Mean token score in [0, 1] and whether every token matched exactly; None if a token is missing."""
    scores = []
    exact = True
    for token in tokens:
        if token in row["haystack"]:
            scores.append(1.0)
            continue
        exact = False
        best = max((SequenceMatcher(None, token, word).ratio() for word in row["words"]), default=0.0)
        if best < FUZZY_WORD_CUTOFF:
            return None
        scores.append(best)
    return sum(scores) / len(scores), exact


def search_exercises(
    index: ExerciseIndex,
    query: str | None = None,
    category: str | None = None,
    muscle: str | None = None,
    equipment: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    if not any(value and str(value).strip() for value in (query, category, muscle, equipment)):
        raise ValueError("Give at least one of query, category, muscle or equipment.")

    rows = index.rows
    if category:
        wanted = category.strip().upper()
        rows = [row for row in rows if row["result"]["category"] == wanted]
    if muscle:
        key = _resolve_filter(muscle, MUSCLE_ALIASES, index.muscles, "muscle")
        rows = [
            row for row in rows
            if row["result"]["primaryMuscles"] is not None
            and key in row["result"]["primaryMuscles"] + row["result"]["secondaryMuscles"]
        ]
    if equipment:
        key = _resolve_filter(equipment, EQUIPMENT_ALIASES, index.equipment, "equipment")
        rows = [
            row for row in rows
            if row["result"]["equipment"] is not None
            and (row["result"]["equipment"] == [] if key == BODYWEIGHT else key in row["result"]["equipment"])
        ]

    if not query or not query.strip():
        ranked = sorted(rows, key=lambda row: (row["result"]["category"], row["result"]["exerciseName"]))
        return [row["result"] for row in ranked[:limit]]

    normalized_query = _match_form(query)
    tokens = normalized_query.split()
    scored = []
    for row in rows:
        match = _match_score(row, tokens)
        if match is None:
            continue
        score, exact = match
        if normalized_query in row["names"]:
            name_rank = 0
        elif any(name.startswith(normalized_query) for name in row["names"]):
            name_rank = 1
        else:
            name_rank = 2
        scored.append((not exact, -score, name_rank, len(row["names"][0]), row["result"]["exerciseName"], row))

    # When some exercises contain every word, approximate matches are noise.
    if any(not item[0] for item in scored):
        scored = [item for item in scored if not item[0]]
    scored.sort(key=lambda item: item[:5])
    return [item[-1]["result"] for item in scored[:limit]]
