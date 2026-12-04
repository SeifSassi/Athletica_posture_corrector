"""Synchronize runnable exercise definitions from config/ into MongoDB."""

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Tuple

from bson import ObjectId

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.database.exercise_repository import ExerciseRepository
from scripts.migrate_squat import build_exercise_doc, build_rule_docs


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def load_config(path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    with path.open("r", encoding="utf-8") as config_file:
        data = json.load(config_file)

    if path.name.lower() == "squat.json":
        exercise = build_exercise_doc(data)
        exercise["family"] = data.get("family", "Lower Body")
        exercise["movement_type"] = data.get("movement_type", "Flexion-Extension")
        rules = build_rule_docs(data, exercise["name"])
        return exercise, rules

    exercise = deepcopy(data.get("exercise") or {})
    rules = deepcopy(data.get("rules") or [])
    if not exercise.get("name") or not exercise.get("primary_joint"):
        raise ValueError(f"{path.name} is missing exercise.name or primary_joint")
    if not isinstance(exercise.get("phase_config"), dict):
        raise ValueError(f"{path.name} is missing phase_config")
    return exercise, rules


def sync_one(repo: ExerciseRepository, path: Path) -> None:
    exercise, rules = load_config(path)
    name = exercise["name"]
    existing = repo.get_exercise_by_name(name)

    # Insert the new rules first so a failed sync does not leave the exercise
    # without its previous working rule set.
    new_rule_ids: List[str] = []
    try:
        for rule in rules:
            rule.setdefault("exercise_name", name)
            new_rule_ids.append(repo.create_rule(rule))

        exercise["rule_ids"] = new_rule_ids
        if existing:
            result = repo.exercises_collection.update_one(
                {"_id": ObjectId(existing["_id"])}, {"$set": exercise}
            )
            if result.matched_count != 1:
                raise RuntimeError(f"Could not update existing exercise: {name}")
            old_rule_ids = []
            for rule_id in existing.get("rule_ids", []):
                try:
                    old_rule_ids.append(ObjectId(str(rule_id)))
                except Exception:
                    continue
            if old_rule_ids:
                repo.rules_collection.delete_many({"_id": {"$in": old_rule_ids}})
            action = "updated"
        else:
            repo.create_exercise(exercise)
            action = "added"

        print(f"[OK] {action}: {name} ({len(new_rule_ids)} rules)")
    except Exception:
        if new_rule_ids:
            object_ids = [ObjectId(rule_id) for rule_id in new_rule_ids]
            repo.rules_collection.delete_many({"_id": {"$in": object_ids}})
        raise


def main() -> int:
    repo = ExerciseRepository()
    paths = sorted(CONFIG_DIR.glob("*.json"))
    if not paths:
        print(f"[ERROR] No exercise configs found in {CONFIG_DIR}")
        return 1

    failures = 0
    for path in paths:
        try:
            sync_one(repo, path)
        except Exception as exc:
            failures += 1
            print(f"[ERROR] {path.name}: {exc}")

    print(f"Sync complete: {len(paths) - failures}/{len(paths)} exercise configs")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
