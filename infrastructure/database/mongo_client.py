"""
Client MongoDB (Singleton Pattern).
Gere la connexion unique a la base de donnees.
"""

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.collection import Collection
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from typing import Optional
from infrastructure.database.mongo_config import MongoConfig


class MongoDBClient:
    """
    Singleton pour gerer la connexion MongoDB.
    Assure qu'une seule connexion est utilisee dans toute l'application.
    """
    
    _instance: Optional['MongoDBClient'] = None
    _client: Optional[MongoClient] = None
    _database: Optional[Database] = None
    
    def __new__(cls):
        """Implementation du pattern Singleton"""
        if cls._instance is None:
            cls._instance = super(MongoDBClient, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialise la connexion si ce n'est pas deja fait"""
        if self._client is None:
            self._connect()
    
    def _connect(self):
        """
        Etablit la connexion a MongoDB.
        
        Raises:
            ConnectionFailure: Si la connexion echoue
        """
        try:
            # Afficher la configuration
            MongoConfig.print_config()
            
            print(f"[MongoDB] Tentative de connexion...")
            
            self._client = MongoClient(
                MongoConfig.MONGO_URI,
                **MongoConfig.get_connection_params()
            )
            
            # Test de la connexion
            self._client.admin.command('ping')
            
            self._database = self._client[MongoConfig.DATABASE_NAME]
            
            connection_type = "MongoDB Atlas (Cloud)" if MongoConfig.is_atlas() else "MongoDB Local"
            print(f"[MongoDB] [OK] Connexion etablie a {connection_type}")
            print(f"[MongoDB] [OK] Base de donnees: '{MongoConfig.DATABASE_NAME}'")
            
        except ServerSelectionTimeoutError as e:
            print(f"[MongoDB] [ERROR] Impossible de se connecter a MongoDB.")
            if MongoConfig.is_atlas():
                print(f"\n  Pour MongoDB Atlas, verifiez:")
                print(f"    1. Votre connexion Internet")
                print(f"    2. L'URI est correct (dans .env ou variable d'environnement)")
                print(f"    3. Le mot de passe ne contient pas <password>")
                print(f"    4. Votre IP est autorisee (Network Access dans Atlas)")
                print(f"    5. L'utilisateur existe (Database Access dans Atlas)")
                print(f"\n  Consultez: MONGODB_ATLAS_GUIDE.md")
            else:
                print(f"  Assurez-vous que MongoDB est demarre sur {MongoConfig.MONGO_URI}")
                print(f"  Ou configurez MongoDB Atlas: voir MONGODB_ATLAS_GUIDE.md")
            raise ConnectionFailure(f"MongoDB non accessible: {e}")
        except Exception as e:
            print(f"[MongoDB] [ERROR] Erreur de connexion: {e}")
            raise
    
    def get_database(self) -> Database:
        """
        Retourne l'instance de la base de donnees.
        
        Returns:
            Database: Instance de la base de donnees MongoDB
        """
        if self._database is None:
            self._connect()
        return self._database
    
    def get_collection(self, collection_name: str) -> Collection:
        """
        Retourne une collection specifique.
        
        Args:
            collection_name: Nom de la collection
        
        Returns:
            Collection: Instance de la collection MongoDB
        """
        return self.get_database()[collection_name]
    
    def close(self):
        """Ferme la connexion MongoDB"""
        if self._client:
            self._client.close()
            self._client = None
            self._database = None
            print("[MongoDB] Connexion fermee")
    
    def is_connected(self) -> bool:
        """
        Verifie si la connexion est active.
        
        Returns:
            bool: True si connecte, False sinon
        """
        try:
            if self._client:
                self._client.admin.command('ping')
                return True
        except:
            pass
        return False
    
    def reset_connection(self):
        """Reinitialise la connexion (utile pour les tests)"""
        self.close()
        self._connect()


# Instance globale (lazy loading)
def get_db_client() -> MongoDBClient:
    """
    Retourne l'instance unique du client MongoDB.
    
    Returns:
        MongoDBClient: Instance du client
    """
    return MongoDBClient()
