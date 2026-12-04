"""
Module de gestion du feedback utilisateur.
Responsabilite: Colorer le squelette, afficher les messages, feedback vocal (optionnel).
Version MongoDB : charge la configuration depuis MongoDB.
"""

import cv2
import numpy as np
from typing import Dict, Tuple, List, Optional
import time
import os
import tempfile
from threading import Thread
from infrastructure.database.exercise_repository import ExerciseRepository

try:
    from gtts import gTTS
    import pygame
    GTTS_AVAILABLE = True
except ImportError:
    GTTS_AVAILABLE = False
    print("[FeedbackManager] gtts ou pygame non disponible - feedback vocal desactive")


class FeedbackManager:
    """
    Gere le feedback visuel et textuel pour l'utilisateur.
    Rend les erreurs visibles et comprehensibles en temps reel.
    Version MongoDB.
    """
    
    def __init__(self, exercise_name: str = "Squat"):
        """
        Initialise le gestionnaire de feedback avec MongoDB.
        
        Args:
            exercise_name: Nom de l'exercice a charger depuis MongoDB
        """
        self.exercise_name = exercise_name
        self.repository = ExerciseRepository()
        self.exercise = self._load_exercise()
        
        # Configuration du feedback (avec valeurs par defaut)
        feedback_config = self.exercise.get('feedback', {}) if self.exercise else {}
        self.correct_color = self._parse_color(feedback_config.get('correct_color', 'green'))
        self.incorrect_color = self._parse_color(feedback_config.get('incorrect_color', 'red'))
        self.audio_enabled = feedback_config.get('audio_enabled', True)  # Active par defaut
        self.visual_overlay = feedback_config.get('visual_overlay', True)
        
        # Systeme anti-spam pour le feedback vocal
        self.last_audio_message = None
        self.last_audio_time = 0
        self.min_audio_interval = 3.0  # Minimum 3 secondes entre messages identiques
        
        # Tracking anti-spam pour les erreurs (par type d'erreur)
        self.error_audio_tracking = {}  # {error_id: last_time}
        self.min_error_audio_interval = 3.0  # 3 secondes entre annonces de la meme erreur
        
        # Initialiser pygame pour l'audio si disponible
        if GTTS_AVAILABLE and self.audio_enabled:
            try:
                pygame.mixer.init()
                print("[FeedbackManager] Feedback vocal active")
            except Exception as e:
                print(f"[FeedbackManager] Erreur initialisation pygame: {e}")
                self.audio_enabled = False
        
        print(f"[FeedbackManager] Feedback initialise depuis MongoDB")
        print(f"  Exercice: {self.exercise_name}")
        print(f"  Couleur correct: {self.correct_color}")
        print(f"  Couleur incorrect: {self.incorrect_color}")
        print(f"  Audio: {'Active' if self.audio_enabled else 'Desactive'}")
        if self.audio_enabled:
            print(f"  Anti-spam erreurs: {self.min_error_audio_interval}s")
    
    def _load_exercise(self) -> dict:
        """
        Charge l'exercice depuis MongoDB.
        
        Returns:
            Dictionnaire de l'exercice
        """
        try:
            exercise = self.repository.get_exercise_by_name(self.exercise_name)
            if not exercise:
                print(f"[FeedbackManager] ATTENTION: Exercice '{self.exercise_name}' non trouve")
                print(f"  Utilisation des valeurs par defaut")
                return {}
            return exercise
        except Exception as e:
            print(f"[FeedbackManager] Erreur de chargement depuis MongoDB: {e}")
            return {}
    
    def _parse_color(self, color_name: str) -> Tuple[int, int, int]:
        """
        Convertit un nom de couleur en tuple BGR.
        
        Args:
            color_name: Nom de la couleur ('green', 'red', etc.)
        
        Returns:
            Tuple (B, G, R)
        """
        color_map = {
            'green': (0, 255, 0),
            'red': (0, 0, 255),
            'yellow': (0, 255, 255),
            'blue': (255, 0, 0),
            'white': (255, 255, 255),
            'black': (0, 0, 0)
        }
        
        return color_map.get(color_name.lower(), (255, 255, 255))
    
    def draw_skeleton(self, frame: np.ndarray, 
                     keypoints: Dict[str, Tuple[float, float]], 
                     is_correct: bool,
                     phase: str = None,
                     errors: List[Dict[str, str]] = None) -> np.ndarray:
        """
        Dessine le squelette avec la couleur appropriee.
        Affiche uniquement les points pertinents pour le squat.
        
        Args:
            frame: Image BGR
            keypoints: Dictionnaire des keypoints
            is_correct: True si le mouvement est correct
            phase: Phase actuelle du squat ('stand', 'down', 'bottom', 'up')
            errors: Liste des erreurs detectees
        
        Returns:
            Frame avec le squelette dessine
        """
        if not self.visual_overlay:
            return frame
        
        frame_copy = frame.copy()
        
        # Phase STAND : tout en orange
        if phase == 'stand':
            color = (0, 165, 255)  # Orange en BGR
            return self._draw_skeleton_single_color(frame_copy, keypoints, color)
        
        # Phases DOWN, BOTTOM, UP : colorer par articulation (vert=correct, rouge=incorrect)
        elif phase in ['down', 'bottom', 'up'] and errors is not None:
            return self._draw_skeleton_by_joint(frame_copy, keypoints, errors)
        
        else:
            # Fallback : comportement standard
            color = self.correct_color if is_correct else self.incorrect_color
            return self._draw_skeleton_single_color(frame_copy, keypoints, color)
    
    def _draw_skeleton_single_color(self, frame: np.ndarray,
                                    keypoints: Dict[str, Tuple[float, float]],
                                    color: Tuple[int, int, int]) -> np.ndarray:
        """
        Dessine tout le squelette avec une seule couleur.
        
        Args:
            frame: Image BGR
            keypoints: Dictionnaire des keypoints
            color: Couleur BGR
        
        Returns:
            Frame avec le squelette dessine
        """
        frame_copy = frame.copy()
        
        # Points pertinents pour le squelette complet
        relevant_joints = [
            'nose',  # Tete
            'left_shoulder', 'right_shoulder',  # Epaules
            'left_elbow', 'right_elbow',  # Coudes
            'left_wrist', 'right_wrist',  # Poignets/Mains
            'left_hip', 'right_hip',  # Hanches
            'left_knee', 'right_knee',  # Genoux
            'left_ankle', 'right_ankle'  # Chevilles
        ]
        
        # Definir les connexions pour le squelette complet
        connections = [
            # Tete aux epaules
            ('nose', 'left_shoulder'),
            ('nose', 'right_shoulder'),
            # Ligne entre epaules
            ('left_shoulder', 'right_shoulder'),
            # Bras gauche
            ('left_shoulder', 'left_elbow'),
            ('left_elbow', 'left_wrist'),
            # Bras droit
            ('right_shoulder', 'right_elbow'),
            ('right_elbow', 'right_wrist'),
            # Torse (epaules aux hanches)
            ('left_shoulder', 'left_hip'),
            ('right_shoulder', 'right_hip'),
            # Hanches
            ('left_hip', 'right_hip'),
            # Jambe gauche
            ('left_hip', 'left_knee'),
            ('left_knee', 'left_ankle'),
            # Jambe droite
            ('right_hip', 'right_knee'),
            ('right_knee', 'right_ankle')
        ]
        
        # Dessiner les lignes
        line_thickness = 2
        for start, end in connections:
            if start in keypoints and end in keypoints:
                pt1 = tuple(map(int, keypoints[start]))
                pt2 = tuple(map(int, keypoints[end]))
                cv2.line(frame_copy, pt1, pt2, color, line_thickness)
        
        # Dessiner les points
        for joint in relevant_joints:
            if joint in keypoints:
                x, y = keypoints[joint]
                cv2.circle(frame_copy, (int(x), int(y)), 5, color, -1)
                cv2.circle(frame_copy, (int(x), int(y)), 6, (255, 255, 255), 1)
        
        return frame_copy
    
    def _draw_skeleton_by_joint(self, frame: np.ndarray,
                               keypoints: Dict[str, Tuple[float, float]],
                               errors: List[Dict[str, str]]) -> np.ndarray:
        """
        Dessine le squelette avec des couleurs par articulation.
        - VERT : parties correctes
        - ROUGE : parties avec erreurs
        
        Utilise pour les phases DOWN, BOTTOM et UP.
        
        Args:
            frame: Image BGR
            keypoints: Dictionnaire des keypoints
            errors: Liste des erreurs detectees
        
        Returns:
            Frame avec le squelette colore par articulation
        """
        frame_copy = frame.copy()
        
        # Identifier les articulations incorrectes a partir des erreurs
        incorrect_joints = set()
        for error in errors:
            # Les erreurs MongoDB contiennent 'metric' au lieu de 'joint'
            metric = error.get('metric', '')
            
            # Mapper les metriques MongoDB vers les articulations
            if 'knee' in metric.lower():
                incorrect_joints.add('knee')
            elif 'hip' in metric.lower():
                incorrect_joints.add('hip')
            elif 'ankle' in metric.lower() or 'heel' in metric.lower():
                incorrect_joints.add('ankle')
            elif 'spine' in metric.lower():
                incorrect_joints.add('spine')
            elif 'neck' in metric.lower():
                incorrect_joints.add('neck')
        
        # Mapping des articulations incorrectes vers les parties du corps a colorier
        joint_to_parts = {
            'knee': ['left_knee', 'right_knee', 'left_hip', 'right_hip', 'left_ankle', 'right_ankle'],
            'hip': ['left_hip', 'right_hip', 'left_knee', 'right_knee'],
            'ankle': ['left_ankle', 'right_ankle', 'left_heel', 'right_heel'],
            'spine': ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip'],
            'neck': ['nose', 'left_shoulder', 'right_shoulder']
        }
        
        # Definir les connexions avec leurs articulations associees
        connections_with_joints = [
            # Cou (neck)
            (('nose', 'left_shoulder'), 'neck'),
            (('nose', 'right_shoulder'), 'neck'),
            # Epaules
            (('left_shoulder', 'right_shoulder'), 'spine'),
            # Bras (toujours vert)
            (('left_shoulder', 'left_elbow'), 'arm'),
            (('left_elbow', 'left_wrist'), 'arm'),
            (('right_shoulder', 'right_elbow'), 'arm'),
            (('right_elbow', 'right_wrist'), 'arm'),
            # Colonne vertebrale (spine)
            (('left_shoulder', 'left_hip'), 'spine'),
            (('right_shoulder', 'right_hip'), 'spine'),
            # Hanches (hip)
            (('left_hip', 'right_hip'), 'hip'),
            # Jambes (knee)
            (('left_hip', 'left_knee'), 'knee'),
            (('right_hip', 'right_knee'), 'knee'),
            # Chevilles (ankle)
            (('left_knee', 'left_ankle'), 'ankle'),
            (('right_knee', 'right_ankle'), 'ankle')
        ]
        
        line_thickness = 2
        green = (0, 255, 0)
        red = (0, 0, 255)
        
        # Dessiner les lignes avec couleurs appropriees
        for (start, end), joint_type in connections_with_joints:
            if start in keypoints and end in keypoints:
                # Determiner la couleur
                if joint_type == 'arm':
                    color = green  # Bras toujours verts
                elif joint_type in incorrect_joints:
                    color = red  # Articulation incorrecte
                else:
                    color = green  # Articulation correcte
                
                pt1 = tuple(map(int, keypoints[start]))
                pt2 = tuple(map(int, keypoints[end]))
                cv2.line(frame_copy, pt1, pt2, color, line_thickness)
        
        # Dessiner les points avec couleurs appropriees
        all_joints = ['nose', 'left_shoulder', 'right_shoulder', 'left_elbow', 'right_elbow',
                     'left_wrist', 'right_wrist', 'left_hip', 'right_hip',
                     'left_knee', 'right_knee', 'left_ankle', 'right_ankle']
        
        for joint_name in all_joints:
            if joint_name in keypoints:
                # Determiner si ce point est incorrect
                is_incorrect = False
                for error_joint, parts in joint_to_parts.items():
                    if error_joint in incorrect_joints and joint_name in parts:
                        is_incorrect = True
                        break
                
                color = red if is_incorrect else green
                x, y = keypoints[joint_name]
                cv2.circle(frame_copy, (int(x), int(y)), 5, color, -1)
                cv2.circle(frame_copy, (int(x), int(y)), 6, (255, 255, 255), 1)
        
        return frame_copy
    
    def draw_status(
        self,
        frame: np.ndarray,
        is_correct: bool,
        status_label: Optional[str] = None,
    ) -> np.ndarray:
        """
        Affiche le statut (CORRECT/INCORRECT) sur la frame.
        
        Args:
            frame: Image BGR
            is_correct: True si correct
        
        Returns:
            Frame avec le statut
        """
        frame_copy = frame.copy()
        
        # Position du statut (coin superieur gauche)
        position = (20, 50)
        
        # Couleur selon le resultat
        color = (0, 165, 255) if status_label else (
            self.correct_color if is_correct else self.incorrect_color
        )
        
        # Label CORRECT/INCORRECT
        label = status_label or ("CORRECT" if is_correct else "INCORRECT")
        
        # Dessiner un fond pour le texte
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 1.5
        thickness = 3
        
        (text_width, text_height), baseline = cv2.getTextSize(label, font, font_scale, thickness)
        
        cv2.rectangle(frame_copy, 
                     (position[0] - 10, position[1] - text_height - 10),
                     (position[0] + text_width + 10, position[1] + baseline + 10),
                     (0, 0, 0), -1)
        
        # Dessiner le texte
        cv2.putText(frame_copy, label, position, font, font_scale, color, thickness)
        
        return frame_copy
    
    def draw_errors(self, frame: np.ndarray, errors: List[Dict[str, str]]) -> np.ndarray:
        """
        Affiche les messages d'erreur sur la frame.
        
        Args:
            frame: Image BGR
            errors: Liste des erreurs detectees
        
        Returns:
            Frame avec les messages d'erreur
        """
        if not errors:
            return frame
        
        frame_copy = frame.copy()
        height, width = frame.shape[:2]
        
        # Position de depart (bas de l'ecran)
        y_start = height - 20 - (len(errors) * 35)
        x_start = 20
        
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.7
        thickness = 2
        
        # Afficher chaque erreur
        for i, error in enumerate(errors):
            message = error.get('message', 'Erreur inconnue')
            severity = error.get('severity', 'medium')
            
            # Couleur selon la severite
            if severity == 'high':
                color = (0, 0, 255)  # Rouge
            elif severity == 'medium':
                color = (0, 165, 255)  # Orange
            else:
                color = (0, 255, 255)  # Jaune
            
            y_position = y_start + (i * 35)
            
            # Dessiner le fond
            (text_width, text_height), baseline = cv2.getTextSize(
                message, font, font_scale, thickness
            )
            
            cv2.rectangle(frame_copy,
                         (x_start - 5, y_position - text_height - 5),
                         (x_start + text_width + 5, y_position + baseline + 5),
                         (0, 0, 0), -1)
            
            # Dessiner le texte
            cv2.putText(frame_copy, message, (x_start, y_position),
                       font, font_scale, color, thickness)
        
        return frame_copy
    
    def draw_info_panel(self, frame: np.ndarray, 
                       is_correct: bool, 
                       errors: List[Dict[str, str]],
                       fps: Optional[float] = None,
                       status_label: Optional[str] = None) -> np.ndarray:
        """
        Dessine un panneau d'information complet.
        
        Args:
            frame: Image BGR
            is_correct: True si correct
            errors: Liste des erreurs
            fps: FPS optionnel
        
        Returns:
            Frame avec le panneau d'info
        """
        frame_copy = frame.copy()
        
        # Dessiner le squelette
        # (on suppose que keypoints sont deja dessines ailleurs)
        
        # Dessiner le statut
        frame_copy = self.draw_status(frame_copy, is_correct, status_label)
        
        # Dessiner les erreurs
        frame_copy = self.draw_errors(frame_copy, errors)
        
        # Dessiner le FPS si fourni
        if fps is not None:
            fps_text = f"FPS: {fps:.1f}"
            cv2.putText(frame_copy, fps_text, (frame.shape[1] - 150, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        return frame_copy
    
    def create_feedback_frame(self, 
                             frame: np.ndarray, 
                             keypoints: Dict[str, Tuple[float, float]],
                             is_correct: bool,
                             errors: List[Dict[str, str]],
                             fps: Optional[float] = None,
                             phase: str = None,
                             status_label: Optional[str] = None) -> np.ndarray:
        """
        Cree une frame complete avec tout le feedback.
        
        Args:
            frame: Frame originale
            keypoints: Keypoints detectes
            is_correct: True si correct
            errors: Liste des erreurs
            fps: FPS optionnel
            phase: Phase actuelle du squat
        
        Returns:
            Frame avec feedback complet
        """
        # Dessiner le squelette avec phase et erreurs
        result_frame = self.draw_skeleton(frame, keypoints, is_correct, phase, errors)
        
        # Ajouter le panneau d'info
        result_frame = self.draw_info_panel(
            result_frame, is_correct, errors, fps, status_label
        )
        
        return result_frame
    
    def play_audio_feedback(self, message: str, force: bool = False):
        """
        Joue un feedback audio avec gestion anti-spam.
        
        Args:
            message: Message a prononcer
            force: Si True, ignore l'anti-spam
        """
        print(f"[FeedbackManager] play_audio_feedback() appele: {message}")
        
        if not self.audio_enabled or not GTTS_AVAILABLE:
            print(f"[FeedbackManager] Audio desactive ou gtts non disponible")
            return
        
        current_time = time.time()
        
        # Anti-spam: verifier si le meme message a ete joue recemment
        if not force:
            if (self.last_audio_message == message and 
                current_time - self.last_audio_time < self.min_audio_interval):
                print(f"[FeedbackManager] Message audio ignore (anti-spam): {message}")
                return
        
        # Mettre a jour le tracking
        self.last_audio_message = message
        self.last_audio_time = current_time
        
        print(f"[FeedbackManager] Lancement du thread audio pour: {message}")
        # Jouer l'audio dans un thread separe pour ne pas bloquer
        thread = Thread(target=self._play_audio_thread, args=(message,))
        thread.daemon = True
        thread.start()
    
    def _play_audio_thread(self, message: str):
        """
        Thread pour jouer l'audio sans bloquer l'application.
        
        Args:
            message: Message a prononcer
        """
        try:
            # Generer le fichier audio avec gTTS
            tts = gTTS(text=message, lang='fr', slow=False)
            
            # Sauvegarder dans un fichier temporaire
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as fp:
                temp_file = fp.name
                tts.save(temp_file)
            
            # Jouer avec pygame
            pygame.mixer.music.load(temp_file)
            pygame.mixer.music.play()
            
            # Attendre la fin de la lecture
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            # Nettoyer le fichier temporaire
            try:
                os.remove(temp_file)
            except:
                pass
                
            print(f"[FeedbackManager] Audio joue: {message}")
            
        except Exception as e:
            print(f"[FeedbackManager] Erreur audio: {e}")
    
    def announce_errors(self, errors: List[Dict], phase: str = None):
        """
        Annonce les erreurs detectees en temps reel avec gestion anti-spam.
        Toutes les erreurs sont annoncees (pas de limitation), mais chaque erreur
        ne peut etre annoncee qu'une fois par intervalle minimum.
        
        Args:
            errors: Liste des erreurs detectees
            phase: Phase actuelle (optionnel, pour contextualiser)
        """
        if not self.audio_enabled or not GTTS_AVAILABLE:
            return
        
        if not errors:
            return
        
        current_time = time.time()
        
        # Nettoyer le tracking des anciennes erreurs (> 60 secondes)
        self._cleanup_error_tracking(current_time)
        
        errors_to_announce = []
        
        # Filtrer les erreurs selon le systeme anti-spam
        for error in errors:
            error_id = error.get('id', error.get('message', 'unknown'))
            
            # Verifier si cette erreur a ete annoncee recemment
            last_announce_time = self.error_audio_tracking.get(error_id, 0)
            
            if current_time - last_announce_time >= self.min_error_audio_interval:
                errors_to_announce.append(error)
                self.error_audio_tracking[error_id] = current_time
        
        # Prioriser par severite (high > medium > low) pour l'ordre d'annonce
        # Mais annoncer TOUTES les erreurs qui ont passe le filtre anti-spam
        if errors_to_announce:
            severity_order = {'high': 0, 'medium': 1, 'low': 2}
            errors_to_announce.sort(
                key=lambda e: severity_order.get(e.get('severity', 'medium'), 1)
            )
        
        # Annoncer toutes les erreurs (pas de limitation)
        for error in errors_to_announce:
            message = error.get('message', 'Erreur detectee')
            severity = error.get('severity', 'medium')
            
            # Formater le message selon la severite
            if severity == 'high':
                audio_message = f"Attention! {message}"
            elif severity == 'low':
                audio_message = f"{message}"
            else:
                audio_message = message
            
            # Jouer l'audio (sans forcer, le systeme anti-spam est deja gere)
            self._play_audio_direct(audio_message)
            print(f"[FeedbackManager] Erreur annoncee ({severity}): {audio_message}")
    
    def _cleanup_error_tracking(self, current_time: float, max_age: float = 60.0):
        """
        Nettoie les anciennes entrees du tracking d'erreurs.
        
        Args:
            current_time: Temps actuel
            max_age: Age maximum en secondes (defaut: 60s)
        """
        errors_to_remove = [
            error_id for error_id, last_time in self.error_audio_tracking.items()
            if current_time - last_time > max_age
        ]
        
        for error_id in errors_to_remove:
            del self.error_audio_tracking[error_id]
        
        if errors_to_remove:
            print(f"[FeedbackManager] Nettoyage tracking: {len(errors_to_remove)} erreurs anciennes supprimees")
    
    def _play_audio_direct(self, message: str):
        """
        Joue un message audio directement sans passer par le systeme anti-spam global.
        Utilise pour les erreurs qui ont leur propre systeme anti-spam.
        
        Args:
            message: Message a prononcer
        """
        if not self.audio_enabled or not GTTS_AVAILABLE:
            return
        
        # Jouer l'audio dans un thread separe
        thread = Thread(target=self._play_audio_thread, args=(message,))
        thread.daemon = True
        thread.start()


# Test unitaire
if __name__ == "__main__":
    import sys
    import os
    
    # Ajouter le repertoire parent au PYTHONPATH
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    
    print("Test du module FeedbackManager")
    
    # Chemin vers la configuration
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'squat.json')
    
    # Creer le gestionnaire
    feedback_manager = FeedbackManager(config_path)
    
    # Creer une frame de test
    test_frame = np.zeros((600, 800, 3), dtype=np.uint8)
    
    # Keypoints de test
    test_keypoints = {
        'left_shoulder': (300, 150),
        'right_shoulder': (500, 150),
        'left_hip': (320, 300),
        'right_hip': (480, 300),
        'left_knee': (330, 450),
        'right_knee': (470, 450),
        'left_ankle': (340, 580),
        'right_ankle': (460, 580)
    }
    
    # Test 1: Squat correct
    print("\n[Test 1: Squat correct]")
    result_correct = feedback_manager.create_feedback_frame(
        test_frame.copy(),
        test_keypoints,
        is_correct=True,
        errors=[],
        fps=30.0
    )
    cv2.imshow("Test Correct", result_correct)
    cv2.waitKey(2000)
    
    # Test 2: Squat incorrect avec erreurs
    print("\n[Test 2: Squat incorrect avec erreurs]")
    test_errors = [
        {
            'id': 'BACK_ROUNDED',
            'joint': 'spine',
            'message': 'Dos trop penche ou arrondi',
            'severity': 'high',
            'value': 150.0
        },
        {
            'id': 'KNEE_TOO_BENT',
            'joint': 'knee',
            'message': 'Genoux trop flechis',
            'severity': 'medium',
            'value': 65.0
        }
    ]
    
    result_incorrect = feedback_manager.create_feedback_frame(
        test_frame.copy(),
        test_keypoints,
        is_correct=False,
        errors=test_errors,
        fps=30.0
    )
    cv2.imshow("Test Incorrect", result_incorrect)
    cv2.waitKey(2000)
    
    cv2.destroyAllWindows()
    print("\n[OK] Test termine")
