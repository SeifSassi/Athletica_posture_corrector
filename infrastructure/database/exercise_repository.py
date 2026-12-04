"""
Repository pour la gestion des exercices et regles.
Pattern Repository : abstraction de l'acces aux donnees.
"""

from typing import Dict, List, Optional
from bson import ObjectId
from infrastructure.database.mongo_client import get_db_client
from infrastructure.database.mongo_config import MongoConfig


class ExerciseRepository:
    """
    Repository pour acceder aux exercices et regles dans MongoDB.
    Centralise toute la logique d'acces aux collections.
    """
    
    def __init__(self):
        """Initialise le repository"""
        self.client = get_db_client()
        self.exercises_collection = self.client.get_collection(MongoConfig.COLLECTION_EXERCISES)
        self.rules_collection = self.client.get_collection(MongoConfig.COLLECTION_RULES)
    
    # ================== EXERCICES ==================
    
    def get_exercise_by_name(self, name: str) -> Optional[Dict]:
        """
        Recupere un exercice par son nom.
        
        Args:
            name: Nom de l'exercice (ex: "Squat")
        
        Returns:
            Dict contenant les donnees de l'exercice, ou None si non trouve
        """
        exercise = self.exercises_collection.find_one({'name': name})
        if exercise:
            # Convertir ObjectId en string pour serialisation
            exercise['_id'] = str(exercise['_id'])
        return exercise
    
    def get_exercise_by_id(self, exercise_id: str) -> Optional[Dict]:
        """
        Recupere un exercice par son ID.
        
        Args:
            exercise_id: ID de l'exercice (string)
        
        Returns:
            Dict contenant les donnees de l'exercice, ou None si non trouve
        """
        try:
            exercise = self.exercises_collection.find_one({'_id': ObjectId(exercise_id)})
            if exercise:
                exercise['_id'] = str(exercise['_id'])
            return exercise
        except:
            return None
    
    def get_all_exercises(self) -> List[Dict]:
        """
        Recupere tous les exercices.
        
        Returns:
            Liste de tous les exercices
        """
        exercises = list(self.exercises_collection.find())
        for exercise in exercises:
            exercise['_id'] = str(exercise['_id'])
        return exercises
    
    def create_exercise(self, exercise_data: Dict) -> str:
        """
        Cree un nouvel exercice.
        
        Args:
            exercise_data: Donnees de l'exercice
        
        Returns:
            ID du nouvel exercice cree
        """
        result = self.exercises_collection.insert_one(exercise_data)
        return str(result.inserted_id)
    
    def update_exercise(self, exercise_id: str, update_data: Dict) -> bool:
        """
        Met a jour un exercice existant.
        
        Args:
            exercise_id: ID de l'exercice
            update_data: Donnees a mettre a jour
        
        Returns:
            True si la mise a jour a reussi, False sinon
        """
        try:
            result = self.exercises_collection.update_one(
                {'_id': ObjectId(exercise_id)},
                {'$set': update_data}
            )
            return result.modified_count > 0
        except:
            return False
    
    # ================== REGLES ==================
    
    def get_rules_by_exercise_name(self, exercise_name: str) -> List[Dict]:
        """
        Recupere toutes les regles d'un exercice par son nom.
        
        Args:
            exercise_name: Nom de l'exercice
        
        Returns:
            Liste des regles associees a cet exercice
        """
        # Recuperer l'exercice
        exercise = self.get_exercise_by_name(exercise_name)
        if not exercise or 'rule_ids' not in exercise:
            return []
        
        # Recuperer les regles par leurs IDs
        rule_ids = [ObjectId(rid) if isinstance(rid, str) else rid 
                    for rid in exercise['rule_ids']]
        
        rules = list(self.rules_collection.find({'_id': {'$in': rule_ids}}))
        
        # Convertir ObjectId en string
        for rule in rules:
            rule['_id'] = str(rule['_id'])
        
        return rules
    
    def get_rules_by_phase(self, exercise_name: str, phase: str) -> List[Dict]:
        """
        Recupere les regles d'un exercice pour une phase specifique.
        
        Args:
            exercise_name: Nom de l'exercice
            phase: Phase du mouvement (ex: "down", "bottom", "up", "stand")
        
        Returns:
            Liste des regles pour cette phase
        """
        all_rules = self.get_rules_by_exercise_name(exercise_name)
        
        # Filtrer par phase
        phase_rules = [
            rule for rule in all_rules
            if rule.get('applies_to', {}).get('phase') == phase
        ]
        
        return phase_rules
    
    def get_rule_by_id(self, rule_id: str) -> Optional[Dict]:
        """
        Recupere une regle par son ID.
        
        Args:
            rule_id: ID de la regle
        
        Returns:
            Dict contenant la regle, ou None si non trouvee
        """
        try:
            rule = self.rules_collection.find_one({'_id': ObjectId(rule_id)})
            if rule:
                rule['_id'] = str(rule['_id'])
            return rule
        except:
            return None
    
    def create_rule(self, rule_data: Dict) -> str:
        """
        Cree une nouvelle regle.
        
        Args:
            rule_data: Donnees de la regle
        
        Returns:
            ID de la nouvelle regle creee
        """
        result = self.rules_collection.insert_one(rule_data)
        return str(result.inserted_id)
    
    def update_rule(self, rule_id: str, update_data: Dict) -> bool:
        """
        Met a jour une regle existante.
        
        Args:
            rule_id: ID de la regle
            update_data: Donnees a mettre a jour
        
        Returns:
            True si la mise a jour a reussi, False sinon
        """
        try:
            result = self.rules_collection.update_one(
                {'_id': ObjectId(rule_id)},
                {'$set': update_data}
            )
            return result.modified_count > 0
        except:
            return False
    
    def delete_rule(self, rule_id: str) -> bool:
        """
        Supprime une regle.
        
        Args:
            rule_id: ID de la regle a supprimer
        
        Returns:
            True si la suppression a reussi, False sinon
        """
        try:
            result = self.rules_collection.delete_one({'_id': ObjectId(rule_id)})
            return result.deleted_count > 0
        except:
            return False
    
    # ================== UTILITAIRES ==================
    
    def count_exercises(self) -> int:
        """Compte le nombre total d'exercices"""
        return self.exercises_collection.count_documents({})
    
    def count_rules(self) -> int:
        """Compte le nombre total de regles"""
        return self.rules_collection.count_documents({})
