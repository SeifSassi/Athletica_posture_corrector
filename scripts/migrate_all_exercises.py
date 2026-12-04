"""
Script de migration : Tous les fichiers JSON vers MongoDB.
Migre tous les exercices du dossier config/ vers MongoDB.
"""

import json
import sys
import os
from typing import Dict
from pathlib import Path

# Ajouter le repertoire parent au path pour les imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.database.exercise_repository import ExerciseRepository
from infrastructure.database.mongo_client import get_db_client


def load_json_config(json_path: str) -> Dict:
    """
    Charge un fichier JSON de configuration.
    
    Args:
        json_path: Chemin vers le fichier JSON
    
    Returns:
        Dict contenant la configuration
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"  [ERROR] Erreur lors du chargement de {json_path}: {e}")
        return None


def migrate_exercise_from_json(json_path: str, repo: ExerciseRepository) -> bool:
    """
    Migre un exercice depuis un fichier JSON vers MongoDB.
    
    Args:
        json_path: Chemin vers le fichier JSON
        repo: Repository pour acceder a MongoDB
    
    Returns:
        True si succes, False sinon
    """
    print(f"\n{'='*60}")
    print(f"Migration de: {os.path.basename(json_path)}")
    print('='*60)
    
    # Charger le JSON
    data = load_json_config(json_path)
    if not data:
        return False
    
    # Extraire les sections
    exercise_data = data.get('exercise', {})
    rules_data = data.get('rules', [])
    
    if not exercise_data:
        print("  [ERROR] Aucune section 'exercise' trouvee dans le JSON")
        return False
    
    exercise_name = exercise_data.get('name', 'Unknown')
    
    # Verifier si l'exercice existe deja
    print(f"\n[1/4] Verification de l'existence de '{exercise_name}'...")
    existing = repo.get_exercise_by_name(exercise_name)
    
    if existing:
        print(f"  ⚠️  L'exercice '{exercise_name}' existe deja dans MongoDB")
        choice = input("  Voulez-vous le remplacer ? (o/N): ").strip().lower()
        
        if choice == 'o':
            # Supprimer l'ancien exercice
            print(f"  ℹ️  Suppression de l'ancien exercice...")
            try:
                # Supprimer d'abord les anciennes regles
                old_rule_ids = existing.get('rule_ids', [])
                for rule_id in old_rule_ids:
                    repo.db.rules.delete_one({'_id': rule_id})
                
                # Supprimer l'exercice
                repo.db.exercises.delete_one({'name': exercise_name})
                print(f"  [OK] Ancien exercice supprime")
            except Exception as e:
                print(f"  [ERROR] Erreur lors de la suppression: {e}")
                return False
        else:
            print(f"  ↩️  Migration annulee pour '{exercise_name}'")
            return False
    else:
        print(f"  [OK] Exercice '{exercise_name}' non trouve (nouveau)")
    
    # Creer les regles
    print(f"\n[2/4] Creation des regles...")
    rule_ids = []
    
    for i, rule_doc in enumerate(rules_data, 1):
        try:
            rule_id = repo.create_rule(rule_doc)
            rule_ids.append(rule_id)
            
            phase = rule_doc.get('applies_to', {}).get('phase', 'null')
            severity = rule_doc.get('severity', 'medium')
            num_checks = len(rule_doc.get('checks', []))
            
            print(f"    [{i}/{len(rules_data)}] Regle creee (Phase: {phase}, Severity: {severity}, Checks: {num_checks}) -> ID: {rule_id}")
        except Exception as e:
            print(f"    [ERROR] Erreur lors de la creation de la regle {i}: {e}")
    
    print(f"  [OK] {len(rule_ids)} regle(s) creee(s)")
    
    # Ajouter les rule_ids a l'exercice
    print(f"\n[3/4] Creation de l'exercice...")
    exercise_data['rule_ids'] = rule_ids
    
    # Supprimer le champ feedback s'il existe (optionnel dans MongoDB)
    if 'feedback' in exercise_data:
        del exercise_data['feedback']
    
    try:
        exercise_id = repo.create_exercise(exercise_data)
        print(f"  [OK] Exercice '{exercise_name}' cree -> ID: {exercise_id}")
    except Exception as e:
        print(f"  [ERROR] Erreur lors de la creation de l'exercice: {e}")
        
        # Nettoyer les regles creees
        print(f"  ℹ️  Nettoyage des regles creees...")
        for rule_id in rule_ids:
            try:
                repo.db.rules.delete_one({'_id': rule_id})
            except:
                pass
        
        return False
    
    # Resume
    print(f"\n[4/4] Resume:")
    print(f"  [OK] Exercice: {exercise_name}")
    print(f"  [OK] Articulation principale: {exercise_data.get('primary_joint', 'N/A')}")
    print(f"  [OK] Orientation camera: {exercise_data.get('camera_orientation', 'N/A')}")
    print(f"  [OK] Nombre de regles: {len(rule_ids)}")
    print(f"  [OK] ID exercice: {exercise_id}")
    
    return True


def main():
    """Point d'entree du script"""
    print("=" * 60)
    print("MIGRATION DE TOUS LES EXERCICES VERS MONGODB")
    print("=" * 60)
    
    # Verifier la connexion MongoDB
    print("\n[Preparation] Verification de MongoDB...")
    try:
        client = get_db_client()
        if not client.is_connected():
            print("[ERROR] Erreur: Impossible de se connecter a MongoDB")
            print("\nAssurez-vous que MongoDB est demarre:")
            print("  Windows: net start MongoDB")
            print("  Linux/Mac: sudo systemctl start mongod")
            sys.exit(1)
        print("[OK] MongoDB connecte")
    except Exception as e:
        print(f"[ERROR] Erreur MongoDB: {e}")
        sys.exit(1)
    
    # Obtenir le repository
    repo = ExerciseRepository()
    
    # Trouver tous les fichiers JSON dans config/
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_dir = os.path.join(script_dir, '..', 'config')
    
    if not os.path.exists(config_dir):
        print(f"\n[ERROR] Erreur: Dossier 'config/' introuvable: {config_dir}")
        sys.exit(1)
    
    # Lister les fichiers JSON
    json_files = list(Path(config_dir).glob('*.json'))
    
    if not json_files:
        print(f"\n[ERROR] Aucun fichier JSON trouve dans {config_dir}")
        sys.exit(1)
    
    print(f"\n[OK] {len(json_files)} fichier(s) JSON trouve(s)")
    print("\nFichiers a migrer:")
    for json_file in json_files:
        print(f"  • {json_file.name}")
    
    # Demander confirmation
    print("\n" + "=" * 60)
    choice = input("Voulez-vous continuer avec la migration ? (O/n): ").strip().lower()
    
    if choice == 'n':
        print("\n↩️  Migration annulee par l'utilisateur")
        sys.exit(0)
    
    # Migrer chaque fichier
    success_count = 0
    failed_count = 0
    
    for json_file in json_files:
        try:
            if migrate_exercise_from_json(str(json_file), repo):
                success_count += 1
            else:
                failed_count += 1
        except Exception as e:
            print(f"\n[ERROR] Erreur inattendue lors de la migration de {json_file.name}: {e}")
            failed_count += 1
    
    # Resume final
    print("\n" + "=" * 60)
    print("MIGRATION TERMINEE")
    print("=" * 60)
    print(f"  [OK] Succes: {success_count}")
    print(f"  [ERROR] Echecs: {failed_count}")
    print(f"  📊 Total: {len(json_files)}")
    print("=" * 60)
    
    if success_count > 0:
        print("\n[OK] Vous pouvez maintenant lancer l'application:")
        print("    python main.py")
    
    if failed_count > 0:
        print(f"\n⚠️  {failed_count} migration(s) ont echoue. Verifiez les messages ci-dessus.")


if __name__ == '__main__':
    main()
