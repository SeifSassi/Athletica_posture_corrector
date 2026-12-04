"""
Script de test de connexion MongoDB Atlas.
Verifie que la connexion fonctionne correctement.
"""

import sys
import os

# Ajouter le repertoire parent au path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# IMPORTANT : Charger .env AVANT d'importer les modules qui utilisent os.getenv()
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("[[OK]] Fichier .env charge")
except ImportError:
    print("[!] python-dotenv non installe, utilisation des variables d'environnement systeme")

from infrastructure.database.mongo_client import get_db_client
from infrastructure.database.mongo_config import MongoConfig
from infrastructure.database.exercise_repository import ExerciseRepository


def test_connection():
    """Test de connexion a MongoDB"""
    print("=" * 60)
    print("TEST DE CONNEXION MONGODB ATLAS")
    print("=" * 60)
    
    try:
        # 1. Afficher la configuration
        print("\n[1/4] Configuration MongoDB")
        MongoConfig.print_config()
        
        # 2. Tester la connexion
        print("\n[2/4] Test de connexion...")
        client = get_db_client()
        
        if client.is_connected():
            print("  [OK] Connexion etablie avec succes !")
        else:
            print("  [ERROR] Echec de la connexion")
            return False
        
        # 3. Tester l'acces a la base de donnees
        print("\n[3/4] Test d'acces a la base de donnees...")
        db = client.get_database()
        
        # Lister les collections
        collections = db.list_collection_names()
        print(f"  Collections disponibles: {collections if collections else 'Aucune (base vide)'}")
        
        # 4. Tester le repository
        print("\n[4/4] Test du repository...")
        repo = ExerciseRepository()
        
        nb_exercises = repo.count_exercises()
        nb_rules = repo.count_rules()
        
        print(f"  Exercices: {nb_exercises}")
        print(f"  Regles: {nb_rules}")
        
        if nb_exercises == 0:
            print("\n  ⚠️  La base de donnees est vide.")
            print("  Executez la migration: python scripts/migrate_all_exercises.py")
        else:
            print("\n  [OK] Base de donnees contient des donnees !")
            
            # Afficher les exercices
            exercises = repo.get_all_exercises()
            print(f"\n  Exercices disponibles:")
            for ex in exercises:
                print(f"    - {ex['name']} (ID: {ex['_id']})")
        
        print("\n" + "=" * 60)
        print("[OK] TEST REUSSI - MongoDB Atlas fonctionne correctement !")
        print("=" * 60)
        return True
        
    except Exception as e:
        print("\n" + "=" * 60)
        print("[ERROR] ERREUR LORS DU TEST")
        print("=" * 60)
        print(f"\nErreur: {e}")
        print("\nVerifiez que:")
        print("  1. Le fichier .env existe et contient votre URI MongoDB Atlas")
        print("  2. L'URI est correct (pas de <password>)")
        print("  3. Votre IP est autorisee dans MongoDB Atlas (Network Access)")
        print("  4. L'utilisateur existe dans MongoDB Atlas (Database Access)")
        print("  5. Votre connexion Internet fonctionne")
        print("\nConsultez: MONGODB_ATLAS_GUIDE.md")
        print("=" * 60)
        
        import traceback
        print("\nDetails de l'erreur:")
        traceback.print_exc()
        
        return False


if __name__ == '__main__':
    success = test_connection()
    sys.exit(0 if success else 1)
