"""
Synchronise Standard Push-Up depuis config/standard_push_up.json vers MongoDB.

Le script remplace les regles liees a l'exercice et met a jour la configuration
de l'exercice sans demander de confirmation interactive.
"""

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List

from bson import ObjectId

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.database.exercise_repository import ExerciseRepository


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "standard_push_up.json"


def _load_config() -> Dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
        return json.load(config_file)


def _object_ids(rule_ids: List[Any]) -> List[ObjectId]:
    object_ids = []
    for rule_id in rule_ids:
        try:
            object_ids.append(ObjectId(str(rule_id)))
        except Exception:
            continue
    return object_ids


def main() -> int:
    data = _load_config()
    exercise_data = deepcopy(data.get("exercise") or {})
    rules_data = deepcopy(data.get("rules") or [])
    exercise_name = str(exercise_data.get("name") or "").strip()

    if not exercise_name:
        print("[ERROR] Nom d'exercice manquant dans standard_push_up.json")
        return 1

    repo = ExerciseRepository()
    existing = repo.get_exercise_by_name(exercise_name)

    if existing:
        old_rule_ids = _object_ids(existing.get("rule_ids", []))
        if old_rule_ids:
            repo.rules_collection.delete_many({"_id": {"$in": old_rule_ids}})

    new_rule_ids = [repo.create_rule(rule) for rule in rules_data]
    exercise_data["rule_ids"] = new_rule_ids

    if existing:
        repo.exercises_collection.update_one(
            {"name": exercise_name},
            {"$set": exercise_data},
        )
        action = "mis a jour"
    else:
        repo.create_exercise(exercise_data)
        action = "cree"

    print(f"[OK] Standard Push-Up {action}")
    print(f"[OK] Regles synchronisees: {len(new_rule_ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
