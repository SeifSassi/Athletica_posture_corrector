"""
Migrate only Squat from legacy JSON format to MongoDB schema used by the app.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List

# Add project root to import path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.database.exercise_repository import ExerciseRepository


COMPARISON_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|==|!=|<|>)\s*(-?\d+(?:\.\d+)?)\s*$")


def load_squat_json(config_path: Path) -> Dict:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_condition_to_checks(condition: str, message: str) -> List[Dict]:
    """Parse conditions like 'a >= 10 and b <= 20' to RuleEngine checks."""
    checks: List[Dict] = []
    if not condition:
        return checks

    parts = [p.strip() for p in condition.split(" and ")]
    for part in parts:
        m = COMPARISON_RE.match(part)
        if not m:
            continue
        metric, op, threshold = m.groups()
        checks.append(
            {
                "metric": metric,
                "op": op,
                "threshold": float(threshold),
                "message_fail": message,
            }
        )

    return checks


def build_exercise_doc(legacy: Dict) -> Dict:
    phase_detection = legacy.get("phase_detection", {})
    phase_cycle = legacy.get("phase_cycle", {})
    feedback = legacy.get("feedback", {})

    # Utiliser le phase_config complet du JSON si disponible,
    # sinon construire un minimum depuis phase_detection
    phase_config = legacy.get("phase_config", {})
    if not phase_config:
        phase_config = {
            "stand_threshold": phase_detection.get("stand_threshold", 130),
            "bottom_threshold": phase_detection.get("bottom_threshold", 90),
            "hysteresis_buffer": 5,
        }

    return {
        "name": legacy.get("exercise", "Squat"),
        "primary_joint": "knee",
        "detection_model": {
            "phase_detection": True,
            "rep_detection": True,
            "time_based": False,
            "unilateral_mode": False,
        },
        "phase_config": phase_config,
        "phase_cycle": {
            "sequence": phase_cycle.get("sequence", ["stand", "down", "bottom", "up", "stand"]),
            "key_phase": phase_cycle.get("key_phase", "bottom"),
            "start_phase": phase_cycle.get("start_phase", "stand"),
            "completion_sequence": phase_cycle.get("completion_sequence", ["stand", "bottom", "stand"]),
        },
        "camera_orientation": "side",
        "rule_ids": [],
        "feedback": {
            "audio_enabled": bool(feedback.get("audio_enabled", True)),
            "correct_color": feedback.get("correct_color", "green"),
            "incorrect_color": feedback.get("incorrect_color", "red"),
            "visual_overlay": bool(feedback.get("visual_overlay", True)),
        },
    }


def build_rule_docs(legacy: Dict, exercise_name: str) -> List[Dict]:
    rule_docs: List[Dict] = []
    rules_by_phase = legacy.get("rules_by_phase", {})

    for phase, rules in rules_by_phase.items():
        for idx, old_rule in enumerate(rules, start=1):
            message = old_rule.get("message", "Form issue detected")
            checks = parse_condition_to_checks(old_rule.get("condition", ""), message)
            if not checks:
                print(f"[WARN] Skipping rule without parseable condition: phase={phase}, index={idx}")
                continue

            rule_docs.append(
                {
                    "exercise_name": exercise_name,
                    "rule_id": old_rule.get("id", f"SQUAT_{phase.upper()}_{idx}"),
                    "joint": old_rule.get("joint", "knee"),
                    "applies_to": {"phase": phase, "side": "both"},
                    "checks": checks,
                    "severity": old_rule.get("severity", "medium"),
                }
            )

    return rule_docs


def delete_existing_exercise(repo: ExerciseRepository, exercise_name: str) -> None:
    existing = repo.get_exercise_by_name(exercise_name)
    if not existing:
        return

    existing_rule_ids = existing.get("rule_ids", [])
    for rid in existing_rule_ids:
        try:
            repo.rules_collection.delete_one({"_id": rid})
        except Exception:
            pass

    repo.exercises_collection.delete_one({"name": exercise_name})
    print(f"[INFO] Existing '{exercise_name}' removed before migration.")


def migrate_squat() -> int:
    repo = ExerciseRepository()

    config_path = Path(__file__).resolve().parent.parent / "config" / "squat.json"
    if not config_path.exists():
        print(f"[ERROR] Missing file: {config_path}")
        return 1

    legacy = load_squat_json(config_path)
    exercise_doc = build_exercise_doc(legacy)
    exercise_name = exercise_doc["name"]
    rule_docs = build_rule_docs(legacy, exercise_name)

    if not rule_docs:
        print("[ERROR] No rules generated. Migration aborted.")
        return 1

    delete_existing_exercise(repo, exercise_name)

    inserted_rule_ids: List[str] = []
    try:
        for rule_doc in rule_docs:
            rid = repo.create_rule(rule_doc)
            inserted_rule_ids.append(rid)

        exercise_doc["rule_ids"] = inserted_rule_ids
        exercise_id = repo.create_exercise(exercise_doc)

        print("=" * 56)
        print("SQUAT MIGRATION SUCCESS")
        print("=" * 56)
        print(f"Exercise ID : {exercise_id}")
        print(f"Rules added : {len(inserted_rule_ids)}")
        print(f"Exercise    : {exercise_name}")
        print("=" * 56)
        return 0
    except Exception as e:
        print(f"[ERROR] Migration failed: {e}")
        # Rollback best effort
        for rid in inserted_rule_ids:
            try:
                repo.rules_collection.delete_one({"_id": rid})
            except Exception:
                pass
        repo.exercises_collection.delete_one({"name": exercise_name})
        return 1


if __name__ == "__main__":
    raise SystemExit(migrate_squat())
