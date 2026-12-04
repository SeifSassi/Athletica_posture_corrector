"""
Assistant de configuration MongoDB Atlas.
Guide l'utilisateur pour configurer MongoDB Atlas etape par etape.
"""

import os
import sys

def print_header(text):
    """Affiche un en-tete"""
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)

def print_step(number, text):
    """Affiche une etape"""
    print(f"\n[Etape {number}] {text}")
    print("-" * 60)

def main():
    print_header("🚀 CONFIGURATION MONGODB ATLAS - ASSISTANT INTERACTIF")
    
    print("\nCe guide va vous aider a configurer MongoDB Atlas (gratuit)")
    print("Duree estimee: 5-10 minutes")
    
    input("\nAppuyez sur Entree pour commencer...")
    
    # Etape 1: Creation du compte
    print_step(1, "Creation d'un compte MongoDB Atlas (gratuit)")
    print("\n1. Ouvrez votre navigateur et allez sur:")
    print("   👉 https://www.mongodb.com/cloud/atlas/register")
    print("\n2. Creez un compte avec votre email")
    print("3. Verifiez votre email et connectez-vous")
    
    input("\n[OK] Appuyez sur Entree une fois connecte...")
    
    # Etape 2: Creation du cluster
    print_step(2, "Creation d'un cluster gratuit")
    print("\n1. Cliquez sur 'Build a Database' ou 'Create'")
    print("2. Choisissez le plan 'M0 FREE' (Shared)")
    print("3. Selectionnez un provider (AWS recommande)")
    print("4. Choisissez une region proche (ex: Europe - Frankfurt)")
    print("5. Cliquez 'Create Cluster' (attendre 2-5 minutes)")
    
    input("\n[OK] Appuyez sur Entree une fois le cluster cree...")
    
    # Etape 3: Utilisateur de base de donnees
    print_step(3, "Creation d'un utilisateur de base de donnees")
    print("\n1. Dans le menu gauche, allez dans 'Database Access'")
    print("2. Cliquez 'Add New Database User'")
    print("3. Choisissez 'Password' comme methode")
    print("4. Username: virtucoach_user (ou autre)")
    print("5. Generez un mot de passe FORT")
    print("   ⚠️  IMPORTANT: Notez bien le mot de passe !")
    print("6. Privileges: 'Read and write to any database'")
    print("7. Cliquez 'Add User'")
    
    input("\n[OK] Appuyez sur Entree une fois l'utilisateur cree...")
    
    username = input("\nEntrez le USERNAME que vous avez cree: ").strip()
    password = input("Entrez le PASSWORD: ").strip()
    
    # Etape 4: Acces reseau
    print_step(4, "Configuration de l'acces reseau")
    print("\n1. Dans le menu gauche, allez dans 'Network Access'")
    print("2. Cliquez 'Add IP Address'")
    print("3. Cliquez 'Allow Access from Anywhere'")
    print("   (IP: 0.0.0.0/0 - sera rempli automatiquement)")
    print("4. Cliquez 'Confirm'")
    
    input("\n[OK] Appuyez sur Entree une fois l'acces configure...")
    
    # Etape 5: Recuperation de l'URI
    print_step(5, "Recuperation de l'URI de connexion")
    print("\n1. Allez dans 'Database' (menu gauche)")
    print("2. Sur votre cluster, cliquez 'Connect'")
    print("3. Choisissez 'Connect your application'")
    print("4. Driver: Python")
    print("5. Copiez l'URI affichee")
    print("\n   Format: mongodb+srv://virtucoach_user:<password>@cluster0.xxxxx.mongodb.net/...")
    
    cluster_uri = input("\nCollez l'URI (sans modifier <password>): ").strip()
    
    # Remplacer <password> par le vrai mot de passe
    if '<password>' in cluster_uri:
        # Encoder les caracteres speciaux
        import urllib.parse
        encoded_password = urllib.parse.quote_plus(password)
        final_uri = cluster_uri.replace('<password>', encoded_password)
    else:
        final_uri = cluster_uri
    
    # Creer le fichier .env
    print_step(6, "Creation du fichier .env")
    
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
    
    env_content = f"""# Configuration MongoDB Atlas
# Genere automatiquement par setup_atlas.py

# URI de connexion MongoDB Atlas
MONGO_URI={final_uri}

# Nom de la base de donnees
MONGO_DB_NAME=virtucoach_db
"""
    
    try:
        with open(env_path, 'w', encoding='utf-8') as f:
            f.write(env_content)
        
        print(f"\n[OK] Fichier .env cree avec succes!")
        print(f"   Emplacement: {env_path}")
    except Exception as e:
        print(f"\n[ERROR] Erreur lors de la creation du fichier .env: {e}")
        print("\nCreez manuellement le fichier .env avec:")
        print("-" * 60)
        print(env_content)
        print("-" * 60)
        sys.exit(1)
    
    # Test de connexion
    print_step(7, "Test de la connexion")
    print("\nNous allons maintenant tester la connexion a MongoDB Atlas...")
    
    input("\nAppuyez sur Entree pour lancer le test...")
    
    # Tester la connexion
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from infrastructure.database.mongo_client import get_db_client
        
        print("\n[Test] Connexion a MongoDB Atlas...")
        client = get_db_client()
        
        if client.is_connected():
            print("[OK] Connexion reussie!")
            
            # Afficher les collections
            db = client.get_database()
            collections = db.list_collection_names()
            print(f"\nCollections existantes: {collections if collections else 'Aucune (base vide)'}")
        else:
            print("[ERROR] Echec de la connexion")
            print("\nVerifiez:")
            print("  1. Que le cluster est bien demarre")
            print("  2. Que l'utilisateur existe")
            print("  3. Que l'acces reseau est configure (0.0.0.0/0)")
            sys.exit(1)
    except Exception as e:
        print(f"[ERROR] Erreur: {e}")
        print("\nVerifiez votre configuration dans le fichier .env")
        sys.exit(1)
    
    # Resume final
    print_header("[OK] CONFIGURATION TERMINEE AVEC SUCCES!")
    
    print("\n📋 Resume:")
    print(f"  • Username: {username}")
    print(f"  • Base de donnees: virtucoach_db")
    print(f"  • Fichier: .env cree")
    print(f"  • Connexion: [OK] Testee avec succes")
    
    print("\n🎯 Prochaines etapes:")
    print("  1. Migrer vos exercices:")
    print("     python scripts/migrate_all_exercises.py")
    print("\n  2. Lancer l'application:")
    print("     python main.py")
    
    print("\n" + "=" * 60)
    print("🎉 Vous etes pret a utiliser VirtuCoach avec MongoDB Atlas!")
    print("=" * 60)

if __name__ == '__main__':
    main()
