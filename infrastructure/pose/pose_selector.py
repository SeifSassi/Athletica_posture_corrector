"""
Module de selection du modele de pose estimation.
Responsabilite: Lire le JSON de l'exercice et decider quel modele utiliser.
"""

import json
from typing import Union
from infrastructure.pose.mediapipe_pose import MediaPipePose
from infrastructure.pose.movenet_pose import MoveNetPose


class PoseSelector:
    """
    Selectionne le modele de pose estimation approprie selon la configuration.
    """
    
    def __init__(self, config_path: str):
        """
        Initialise le selecteur avec le fichier de configuration.
        
        Args:
            config_path: Chemin vers le fichier JSON de configuration
        """
        self.config_path = config_path
        self.config = self._load_config()
        self.pose_model = None
    
    def _load_config(self) -> dict:
        """
        Charge la configuration depuis le fichier JSON.
        
        Returns:
            Dictionnaire de configuration
        """
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            print(f"[PoseSelector] Configuration chargee: {self.config_path}")
            return config
        except FileNotFoundError:
            print(f"[PoseSelector] Erreur: Fichier non trouve {self.config_path}")
            raise
        except json.JSONDecodeError as e:
            print(f"[PoseSelector] Erreur JSON: {e}")
            raise
    
    def select_model(self) -> Union[MediaPipePose, MoveNetPose]:
        """
        Selectionne et initialise le modele approprie.
        
        Returns:
            Instance du modele de pose (MediaPipePose ou MoveNetPose)
        """
        # Recuperer les criteres de selection
        criteria = self.config.get('pose_estimation_criteria', {})
        
        precision_level = criteria.get('precision_level', 'high')
        speed_priority = criteria.get('speed_priority', 'medium')
        required_keypoints = criteria.get('required_keypoints', 6)
        
        print(f"[PoseSelector] Criteres de selection:")
        print(f"  - Niveau de precision: {precision_level}")
        print(f"  - Priorite vitesse: {speed_priority}")
        print(f"  - Keypoints requis: {required_keypoints}")
        
        # Logique de selection
        if precision_level == 'high' or required_keypoints > 15:
            # MediaPipe pour haute precision ou beaucoup de keypoints
            print("[PoseSelector] [OK] Selection: MediaPipe (precision elevee)")
            self.pose_model = MediaPipePose(
                min_detection_confidence=0.7,
                min_tracking_confidence=0.5,
                smoothing_factor=0.5  # Lissage pour reduire le tremblement
            )
        
        elif speed_priority == 'high':
            # MoveNet pour vitesse elevee
            print("[PoseSelector] [OK] Selection: MoveNet (vitesse elevee)")
            self.pose_model = MoveNetPose(input_size=192)  # Lightning version
        
        else:
            # Par defaut: MediaPipe (meilleur compromis)
            print("[PoseSelector] [OK] Selection: MediaPipe (defaut)")
            self.pose_model = MediaPipePose(
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
                smoothing_factor=0.5  # Lissage pour reduire le tremblement
            )
        
        return self.pose_model
    
    def get_model_info(self) -> dict:
        """
        Retourne les informations sur le modele selectionne.
        
        Returns:
            Dictionnaire avec les infos du modele
        """
        if self.pose_model is None:
            return {"status": "not_initialized"}
        
        model_type = type(self.pose_model).__name__
        
        info = {
            "model_type": model_type,
            "precision": "high" if model_type == "MediaPipePose" else "medium",
            "speed": "medium" if model_type == "MediaPipePose" else "high",
            "keypoints_count": 33 if model_type == "MediaPipePose" else 17
        }
        
        return info
    
    def get_exercise_info(self) -> dict:
        """
        Retourne les informations sur l'exercice configure.
        
        Returns:
            Dictionnaire avec les infos de l'exercice
        """
        return {
            "exercise": self.config.get("exercise", "Unknown"),
            "family": self.config.get("family", "Unknown"),
            "movement_type": self.config.get("movement_type", "Unknown"),
            "joints": self.config.get("joints", [])
        }
    
    def close(self):
        """
        Libere les ressources du modele.
        """
        if self.pose_model:
            try:
                self.pose_model.close()
            except:
                pass
        print("[PoseSelector] Ressources liberees")


# Test unitaire
if __name__ == "__main__":
    import sys
    import os
    
    # Ajouter le repertoire parent au PYTHONPATH
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    
    print("Test du module PoseSelector")
    
    # Chemin vers la configuration
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'squat.json')
    
    try:
        # Creer le selecteur
        selector = PoseSelector(config_path)
        
        # Afficher les infos de l'exercice
        exercise_info = selector.get_exercise_info()
        print(f"\n[Exercice]")
        print(f"  Nom: {exercise_info['exercise']}")
        print(f"  Famille: {exercise_info['family']}")
        print(f"  Type: {exercise_info['movement_type']}")
        print(f"  Articulations: {', '.join(exercise_info['joints'])}")
        
        # Selectionner le modele
        print("\n[Selection du modele]")
        model = selector.select_model()
        
        # Afficher les infos du modele
        model_info = selector.get_model_info()
        print(f"\n[Modele selectionne]")
        print(f"  Type: {model_info['model_type']}")
        print(f"  Precision: {model_info['precision']}")
        print(f"  Vitesse: {model_info['speed']}")
        print(f"  Keypoints: {model_info['keypoints_count']}")
        
        # Nettoyer
        selector.close()
        
        print("\n[OK] Test termine avec succes")
    
    except Exception as e:
        print(f"\n[ERROR] Erreur: {e}")
        import traceback
        traceback.print_exc()
