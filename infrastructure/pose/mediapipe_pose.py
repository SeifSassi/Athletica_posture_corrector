"""
Module d'interface pour la pose estimation avec MediaPipe.
Responsabilite: Executer la pose estimation et retourner les keypoints normalises.
"""

import cv2
import numpy as np
from typing import Dict, Tuple, Optional

try:
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    from mediapipe import solutions
    from mediapipe.framework.formats import landmark_pb2
    MEDIAPIPE_AVAILABLE = True
    print("[MediaPipePose] MediaPipe importe (nouvelle API tasks)")
except (ImportError, AttributeError) as e:
    print(f"[MediaPipePose] Nouvelle API non disponible, tentative ancienne API...")
    try:
        import mediapipe as mp
        MEDIAPIPE_AVAILABLE = True
    except Exception as e2:
        print(f"[MediaPipePose] MediaPipe non disponible: {e2}")
        MEDIAPIPE_AVAILABLE = False
        mp = None


class MediaPipePose:
    """
    Wrapper pour MediaPipe Pose estimation.
    Offre une precision elevee pour la detection des keypoints.
    """
    
    # Mapping des keypoints MediaPipe vers noms lisibles
    KEYPOINT_MAPPING = {
        'nose': 0,
        'left_eye_inner': 1,
        'left_eye': 2,
        'left_eye_outer': 3,
        'right_eye_inner': 4,
        'right_eye': 5,
        'right_eye_outer': 6,
        'left_ear': 7,
        'right_ear': 8,
        'mouth_left': 9,
        'mouth_right': 10,
        'left_shoulder': 11,
        'right_shoulder': 12,
        'left_elbow': 13,
        'right_elbow': 14,
        'left_wrist': 15,
        'right_wrist': 16,
        'left_pinky': 17,
        'right_pinky': 18,
        'left_index': 19,
        'right_index': 20,
        'left_thumb': 21,
        'right_thumb': 22,
        'left_hip': 23,
        'right_hip': 24,
        'left_knee': 25,
        'right_knee': 26,
        'left_ankle': 27,
        'right_ankle': 28,
        'left_heel': 29,
        'right_heel': 30,
        'left_foot_index': 31,
        'right_foot_index': 32
    }
    
    def __init__(self, min_detection_confidence: float = 0.5, 
                 min_tracking_confidence: float = 0.5,
                 smoothing_factor: float = 0.5):
        """
        Initialise MediaPipe Pose.
        
        Args:
            min_detection_confidence: Confiance minimale pour la detection
            min_tracking_confidence: Confiance minimale pour le tracking
            smoothing_factor: Facteur de lissage EMA (0.0-1.0). 
                             0.0 = PAS DE LISSAGE (peut trembler beaucoup)
                             0.3 = BON EQUILIBRE (leger lissage)
                             0.5 = TRES STABLE (recommande - reduit vibrations)
                             0.7 = ULTRA STABLE (peut avoir du lag)
                             Formule: smooth = alpha*previous + (1-alpha)*current
        """
        # Systeme de lissage EMA pour reduire le tremblement
        self.smoothing_factor = smoothing_factor
        self.previous_keypoints = None  # Stocke les keypoints de la frame precedente
        
        print(f"[MediaPipePose] Initialisation avec EMA smoothing={smoothing_factor}")
        
        if not MEDIAPIPE_AVAILABLE or mp is None:
            print("[MediaPipePose] ERREUR: MediaPipe non disponible")
            raise RuntimeError(
                "MediaPipe is unavailable; install the project dependencies before starting a workout."
            )
        
        try:
            # Chercher le modele telecharge
            import os
            # Obtenir le repertoire racine du projet (2 niveaux au-dessus)
            script_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            model_path = os.path.join(script_dir, 'models', 'pose_landmarker_heavy.task')
            
            if not os.path.exists(model_path):
                print(f"[MediaPipePose] Modele non trouve: {model_path}")
                print("[MediaPipePose] Executez: python download_model.py")
                raise FileNotFoundError("Modele MediaPipe manquant")
            
            # Utiliser la nouvelle API tasks de MediaPipe
            base_options = python.BaseOptions(model_asset_path=model_path)
            options = vision.PoseLandmarkerOptions(
                base_options=base_options,
                running_mode=vision.RunningMode.VIDEO,
                min_pose_detection_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence
            )
            self.pose_detector = vision.PoseLandmarker.create_from_options(options)
            self.pose = None  # Pas utilise avec nouvelle API
            self.simulation_mode = False
            self.frame_timestamp = 0
            print(f"[MediaPipePose] Modele initialise avec nouvelle API: {os.path.basename(model_path)}")
        except Exception as e:
            print(f"[MediaPipePose] Erreur avec nouvelle API: {e}")
            print("[MediaPipePose] Tentative avec ancienne API...")
            
            # Fallback vers ancienne API si disponible
            try:
                self.mp_pose = mp.solutions.pose
                self.pose = self.mp_pose.Pose(
                    min_detection_confidence=min_detection_confidence,
                    min_tracking_confidence=min_tracking_confidence,
                    model_complexity=1
                )
                self.pose_detector = None
                self.simulation_mode = False
                print("[MediaPipePose] Modele initialise avec ancienne API")
            except Exception as e2:
                print(f"[MediaPipePose] Erreur ancienne API: {e2}")
                raise RuntimeError(
                    "Could not initialize either MediaPipe pose API; refusing to use simulated landmarks."
                ) from e2
    
    def process_frame(self, frame: np.ndarray) -> Optional[Dict[str, Tuple[float, float]]]:
        """
        Traite une frame et extrait les keypoints avec lissage temporel.
        
        Args:
            frame: Image BGR (OpenCV format)
        
        Returns:
            Dictionnaire {nom_joint: (x, y)} ou None si pas de pose detectee
        """
        if frame is None:
            return None
        
        # Mode simulation si MediaPipe non disponible
        if self.simulation_mode:
            print("[MediaPipePose] ⚠️ MODE SIMULATION - Keypoints ne bougent PAS!")
            return self._simulate_keypoints(frame)
        
        # Extraire les keypoints bruts
        raw_keypoints = None
        
        # Nouvelle API (tasks)
        if self.pose_detector is not None:
            raw_keypoints = self._process_frame_new_api(frame)
        
        # Ancienne API (solutions)
        elif self.pose is not None:
            raw_keypoints = self._process_frame_old_api(frame)
        else:
            print("[MediaPipePose] ⚠️ AUCUNE API - Mode simulation!")
            raw_keypoints = self._simulate_keypoints(frame)
        
        # Si pas de keypoints detectes
        if raw_keypoints is None:
            return None

        metadata = {
            key: value
            for key, value in raw_keypoints.items()
            if isinstance(key, str) and key.startswith('_')
        }
        pose_keypoints = {
            key: value
            for key, value in raw_keypoints.items()
            if not (isinstance(key, str) and key.startswith('_'))
        }

        if not pose_keypoints:
            return None
        
        # Appliquer le lissage temporel (si smoothing_factor > 0)
        if self.smoothing_factor > 0:
            keypoints = self._smooth_keypoints(pose_keypoints)
        else:
            # Pas de lissage - retourner les keypoints bruts (meilleur tracking)
            keypoints = pose_keypoints

        keypoints.update(metadata)
        return keypoints
    
    def _smooth_keypoints(self, current_keypoints: Dict[str, Tuple[float, float]]) -> Dict[str, Tuple[float, float]]:
        """
        Applique un filtre EMA (Exponential Moving Average) pour lisser les keypoints.
        Reduit le tremblement tout en gardant la reactivite.
        
        Args:
            current_keypoints: Keypoints de la frame actuelle
        
        Returns:
            Keypoints lisses
        """
        # Si pas de keypoints precedents, retourner les actuels
        if self.previous_keypoints is None:
            self.previous_keypoints = current_keypoints
            return current_keypoints
        
        smoothed = {}
        alpha = self.smoothing_factor  # Facteur de lissage
        
        for joint_name, (curr_x, curr_y) in current_keypoints.items():
            # Recuperer la position precedente
            if joint_name in self.previous_keypoints:
                prev_x, prev_y = self.previous_keypoints[joint_name]
                
                # Formule EMA: smooth = alpha * previous + (1 - alpha) * current
                smooth_x = alpha * prev_x + (1 - alpha) * curr_x
                smooth_y = alpha * prev_y + (1 - alpha) * curr_y
                
                smoothed[joint_name] = (smooth_x, smooth_y)
            else:
                # Nouveau joint, pas de lissage possible
                smoothed[joint_name] = (curr_x, curr_y)
        
        # Mettre a jour l'historique
        self.previous_keypoints = smoothed
        
        return smoothed
    
    def _process_frame_new_api(self, frame: np.ndarray) -> Optional[Dict[str, Tuple[float, float]]]:
        """
        Traite une frame avec la nouvelle API tasks.
        """
        try:
            # Convertir BGR vers RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Creer l'image MediaPipe
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
            
            # Incrementer le timestamp (en millisecondes)
            self.frame_timestamp += 33  # ~30 FPS
            
            # Detecter les poses
            detection_result = self.pose_detector.detect_for_video(mp_image, self.frame_timestamp)
            
            # Verifier si une pose a ete detectee
            if not detection_result.pose_landmarks:
                return None
            
            # Extraire les keypoints de la premiere pose detectee
            pose_landmarks = detection_result.pose_landmarks[0]
            
            keypoints = {}
            visibility = {}
            presence = {}
            height, width = frame.shape[:2]
            
            for name, index in self.KEYPOINT_MAPPING.items():
                if index < len(pose_landmarks):
                    landmark = pose_landmarks[index]
                    
                    # Convertir les coordonnees normalisees en pixels
                    x = landmark.x * width
                    y = landmark.y * height
                    
                    keypoints[name] = (x, y)

                    landmark_visibility = getattr(landmark, 'visibility', None)
                    if landmark_visibility is not None:
                        visibility[name] = float(landmark_visibility)

                    landmark_presence = getattr(landmark, 'presence', None)
                    if landmark_presence is not None:
                        presence[name] = float(landmark_presence)

            keypoints['_meta'] = {
                'frame_width': width,
                'frame_height': height,
                'visibility': visibility,
                'presence': presence,
            }
            
            return keypoints
        
        except Exception as e:
            print(f"[MediaPipePose] Erreur traitement nouvelle API: {e}")
            return None
    
    def _process_frame_old_api(self, frame: np.ndarray) -> Optional[Dict[str, Tuple[float, float]]]:
        """
        Traite une frame avec l'ancienne API solutions.
        """
        # Convertir BGR vers RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Traiter la frame
        results = self.pose.process(frame_rgb)
        
        # Verifier si une pose a ete detectee
        if results.pose_landmarks is None:
            return None
        
        # Extraire les keypoints
        keypoints = {}
        visibility = {}
        presence = {}
        height, width = frame.shape[:2]
        
        for name, index in self.KEYPOINT_MAPPING.items():
            landmark = results.pose_landmarks.landmark[index]
            
            # Convertir les coordonnees normalisees en pixels
            x = landmark.x * width
            y = landmark.y * height
            
            keypoints[name] = (x, y)

            landmark_visibility = getattr(landmark, 'visibility', None)
            if landmark_visibility is not None:
                visibility[name] = float(landmark_visibility)

            landmark_presence = getattr(landmark, 'presence', None)
            if landmark_presence is not None:
                presence[name] = float(landmark_presence)

        keypoints['_meta'] = {
            'frame_width': width,
            'frame_height': height,
            'visibility': visibility,
            'presence': presence,
        }
        
        return keypoints
    
    def _simulate_keypoints(self, frame: np.ndarray) -> Dict[str, Tuple[float, float]]:
        """
        Mode simulation pour developpement sans MediaPipe.
        Genere des keypoints factices au centre de l'image.
        
        Args:
            frame: Image BGR
        
        Returns:
            Keypoints simules
        """
        height, width = frame.shape[:2]
        cx, cy = width // 2, height // 2
        
        # Keypoints simules en position debout
        keypoints = {
            'nose': (cx, cy - 150),
            'left_shoulder': (cx - 60, cy - 100),
            'right_shoulder': (cx + 60, cy - 100),
            'left_elbow': (cx - 80, cy - 50),
            'right_elbow': (cx + 80, cy - 50),
            'left_wrist': (cx - 90, cy),
            'right_wrist': (cx + 90, cy),
            'left_hip': (cx - 40, cy + 20),
            'right_hip': (cx + 40, cy + 20),
            'left_knee': (cx - 45, cy + 100),
            'right_knee': (cx + 45, cy + 100),
            'left_ankle': (cx - 50, cy + 180),
            'right_ankle': (cx + 50, cy + 180)
        }
        keypoints['_meta'] = {
            'frame_width': width,
            'frame_height': height,
            'visibility': {name: 1.0 for name in keypoints},
            'presence': {name: 1.0 for name in keypoints},
        }
        
        return keypoints
    
    def get_landmarks_3d(self, frame: np.ndarray) -> Optional[list]:
        """
        Retourne les landmarks 3D (x, y, z) si disponibles.
        
        Args:
            frame: Image BGR
        
        Returns:
            Liste de landmarks 3D ou None
        """
        if self.simulation_mode or self.pose is None:
            return None
        
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(frame_rgb)
        
        if results.pose_world_landmarks:
            return results.pose_world_landmarks.landmark
        
        return None
    
    def draw_pose(self, frame: np.ndarray, 
                  keypoints: Dict[str, Tuple[float, float]], 
                  color: Tuple[int, int, int] = (0, 255, 0)) -> np.ndarray:
        """
        Dessine le squelette sur la frame.
        
        Args:
            frame: Image BGR
            keypoints: Dictionnaire des keypoints
            color: Couleur du squelette (B, G, R)
        
        Returns:
            Frame avec le squelette dessine
        """
        frame_copy = frame.copy()
        
        # Connexions du squelette
        connections = [
            ('left_shoulder', 'right_shoulder'),
            ('left_shoulder', 'left_elbow'),
            ('left_elbow', 'left_wrist'),
            ('right_shoulder', 'right_elbow'),
            ('right_elbow', 'right_wrist'),
            ('left_shoulder', 'left_hip'),
            ('right_shoulder', 'right_hip'),
            ('left_hip', 'right_hip'),
            ('left_hip', 'left_knee'),
            ('left_knee', 'left_ankle'),
            ('right_hip', 'right_knee'),
            ('right_knee', 'right_ankle')
        ]
        
        # Dessiner les connexions
        for start, end in connections:
            if start in keypoints and end in keypoints:
                pt1 = tuple(map(int, keypoints[start]))
                pt2 = tuple(map(int, keypoints[end]))
                cv2.line(frame_copy, pt1, pt2, color, 2)
        
        # Dessiner les points
        for joint, point in keypoints.items():
            if isinstance(joint, str) and joint.startswith('_'):
                continue
            x, y = point[:2]
            cv2.circle(frame_copy, (int(x), int(y)), 5, color, -1)
        
        return frame_copy
    
    def close(self):
        """
        Libere les ressources.
        """
        try:
            if self.pose_detector is not None:
                self.pose_detector.close()
            elif self.pose is not None:
                self.pose.close()
        except:
            pass
        print("[MediaPipePose] Ressources liberees")
    
    def __del__(self):
        """
        Destructeur pour liberer les ressources.
        """
        try:
            self.close()
        except:
            pass


# Test unitaire
if __name__ == "__main__":
    print("Test du module MediaPipePose")
    
    pose_detector = MediaPipePose()
    cap = cv2.VideoCapture(0)
    
    print("Camera active. Appuyez sur 'q' pour quitter.")
    
    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            # Detecter la pose
            keypoints = pose_detector.process_frame(frame)
            
            if keypoints:
                # Dessiner le squelette
                frame = pose_detector.draw_pose(frame, keypoints)
                
                # Afficher quelques keypoints importants
                for joint in ['left_hip', 'left_knee', 'left_ankle']:
                    if joint in keypoints:
                        x, y = keypoints[joint]
                        cv2.putText(frame, joint, (int(x), int(y)-10), 
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            
            cv2.imshow('MediaPipe Pose Test', frame)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    
    finally:
        cap.release()
        cv2.destroyAllWindows()
        pose_detector.close()
        print("Test termine")
