"""
Configuration de la connexion MongoDB.
Supporte MongoDB Atlas (cloud) et MongoDB local.
"""

import os
from pathlib import Path

# Charger les variables d'environnement depuis le fichier .env
try:
    from dotenv import load_dotenv
    # Chercher le fichier .env a la racine du projet
    # __file__ = infrastructure/database/mongo_config.py
    # parent.parent.parent = racine du projet
    env_path = Path(__file__).parent.parent.parent / '.env'
    load_dotenv(dotenv_path=env_path)
    print(f"[MongoDB] Fichier .env charge depuis {env_path}")
except ImportError:
    print("[MongoDB] python-dotenv non installe. Utilisez les variables d'environnement systeme.")
except Exception as e:
    print(f"[MongoDB] Erreur lors du chargement du .env: {e}")


class MongoConfig:
    """Configuration centralisee pour MongoDB"""
    
    # URI de connexion MongoDB
    # Par defaut : localhost
    # Pour MongoDB Atlas (cloud) : mongodb+srv://user:password@cluster.mongodb.net/
    MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
    
    # Nom de la base de donnees
    DATABASE_NAME = os.getenv('MONGO_DB_NAME', 'virtucoach_db')
    
    # Noms des collections
    COLLECTION_EXERCISES = 'exercises'
    COLLECTION_RULES = 'rules'
    COLLECTION_SESSIONS = 'sessions'  # Pour futures fonctionnalites
    
    # Timeout de connexion (ms)
    CONNECTION_TIMEOUT = 5000
    
    # Timeout d'operation (ms) - augmente pour MongoDB Atlas
    SERVER_SELECTION_TIMEOUT = 10000
    
    @classmethod
    def get_connection_params(cls):
        """
        Retourne les parametres de connexion MongoDB.
        
        Returns:
            dict: Parametres de connexion
        """
        return {
            'serverSelectionTimeoutMS': cls.SERVER_SELECTION_TIMEOUT,
            'connectTimeoutMS': cls.CONNECTION_TIMEOUT,
        }
    
    @classmethod
    def is_atlas(cls):
        """
        Detecte si on utilise MongoDB Atlas.
        
        Returns:
            bool: True si MongoDB Atlas, False sinon
        """
        return 'mongodb+srv://' in cls.MONGO_URI or 'mongodb.net' in cls.MONGO_URI
    
    @classmethod
    def print_config(cls):
        """Affiche la configuration (sans afficher le mot de passe)"""
        uri_display = cls.MONGO_URI
        if '@' in uri_display:
            # Masquer le mot de passe
            parts = uri_display.split('@')
            if '://' in parts[0]:
                protocol, credentials = parts[0].split('://')
                if ':' in credentials:
                    user = credentials.split(':')[0]
                    uri_display = f"{protocol}://{user}:****@{parts[1]}"
        
        print(f"[MongoDB Config]")
        print(f"  Type: {'Atlas (Cloud)' if cls.is_atlas() else 'Local'}")
        print(f"  URI: {uri_display}")
        print(f"  Database: {cls.DATABASE_NAME}")
