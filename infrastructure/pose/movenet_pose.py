"""
Module d'interface pour la pose estimation avec MoveNet (TensorFlow Lite).
Responsabilite: Alternative rapide a MediaPipe pour les appareils avec ressources limitees.
"""

import cv2
import numpy as np
from typing import Dict, Tuple, Optional

try:
    import tensorflow as tf
except ImportError:
    print("[MoveNetPose] TensorFlow non installe, utiliser MediaPipe a la place")
    tf = None


class MoveNetPose:
    """
    Wrapper pour MoveNet (TensorFlow Lite).
    Offre une vitesse elevee mais precision moyenne.
    """
    
    # Mapping des keypoints MoveNet (17 keypoints)
    KEYPOINT_MAPPING = {
        'nose': 0,
        'left_eye': 1,
        'right_eye': 2,
        'left_ear': 3,
        'right_ear': 4,
        'left_shoulder': 5,
        'right_shoulder': 6,
        'left_elbow': 7,
        'right_elbow': 8,
        'left_wrist': 9,
        'right_wrist': 10,
        'left_hip': 11,
        'right_hip': 12,
        'left_knee': 13,
        'right_knee': 14,
        'left_ankle': 15,
        'right_ankle': 16
    }
    
    def __init__(self, model_path: Optional[str] = None, input_size: int = 192):
        """
        Initialise MoveNet.
        
        Args:
            model_path: Chemin vers le modele .tflite (None pour version par defaut)
            input_size: Taille d'entree (192 = Lightning, 256 = Thunder)
        """
        self.input_size = input_size
        self.interpreter = None
        
        if tf is None:
            print("[MoveNetPose] TensorFlow non disponible, mode simulation")
            self.simulation_mode = True
            return
        
        self.simulation_mode = False
        
        # Charger le modele TFLite
        try:
            if model_path:
                self.interpreter = tf.lite.Interpreter(model_path=model_path)
            else:
                # Mode simulation sans modele
                print("[MoveNetPose] Aucun modele fourni, mode simulation")
                self.simulation_mode = True
                return
            
            self.interpreter.allocate_tensors()
            self.input_details = self.interpreter.get_input_details()
            self.output_details = self.interpreter.get_output_details()
            
            print(f"[MoveNetPose] Modele charge (vitesse elevee, input_size={input_size})")
        
        except Exception as e:
            print(f"[MoveNetPose] Erreur de chargement du modele: {e}")
            print("[MoveNetPose] Mode simulation active")
            self.simulation_mode = True
    
    def process_frame(self, frame: np.ndarray) -> Optional[Dict[str, Tuple[float, float]]]:
        """
        Traite une frame et extrait les keypoints.
        
        Args:
            frame: Image BGR (OpenCV format)
        
        Returns:
            Dictionnaire {nom_joint: (x, y)} ou None
        """
        if frame is None:
            return None
        
        # Mode simulation (pour developpement sans modele)
        if self.simulation_mode:
            return self._simulate_keypoints(frame)
        
        # Pretraiter l'image
        input_image = self._preprocess(frame)
        
        # Executer l'inference
        self.interpreter.set_tensor(self.input_details[0]['index'], input_image)
        self.interpreter.invoke()
        
        # Recuperer les keypoints
        keypoints_with_scores = self.interpreter.get_tensor(self.output_details[0]['index'])
        
        # Extraire les keypoints (format: [1, 1, 17, 3] -> [y, x, score])
        keypoints = self._extract_keypoints(keypoints_with_scores[0][0], frame.shape)
        
        return keypoints
    
    def _preprocess(self, frame: np.ndarray) -> np.ndarray:
        """
        Pretraite l'image pour MoveNet.
        
        Args:
            frame: Image BGR
        
        Returns:
            Image pretraitee pour le modele
        """
        # Redimensionner
        img = cv2.resize(frame, (self.input_size, self.input_size))
        
        # Convertir BGR -> RGB
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        
        # Normaliser [0, 255] -> [0, 1]
        img = img.astype(np.float32) / 255.0
        
        # Ajouter dimension batch
        img = np.expand_dims(img, axis=0)
        
        return img
    
    def _extract_keypoints(self, keypoints_data: np.ndarray, 
                          frame_shape: Tuple[int, int, int]) -> Dict[str, Tuple[float, float]]:
        """
        Extrait et convertit les keypoints en coordonnees pixel.
        
        Args:
            keypoints_data: Donnees brutes des keypoints [17, 3]
            frame_shape: (height, width, channels)
        
        Returns:
            Dictionnaire des keypoints
        """
        height, width = frame_shape[:2]
        keypoints = {}
        visibility = {}
        
        for name, index in self.KEYPOINT_MAPPING.items():
            y, x, score = keypoints_data[index]
            
            # Confiance minimale
            if score < 0.3:
                continue
            
            # Convertir coordonnees normalisees en pixels
            keypoints[name] = (x * width, y * height)
            visibility[name] = float(score)

        if not keypoints:
            return keypoints

        keypoints['_meta'] = {
            'frame_width': width,
            'frame_height': height,
            'visibility': visibility,
            'presence': visibility.copy(),
        }
        
        return keypoints
    
    def _simulate_keypoints(self, frame: np.ndarray) -> Dict[str, Tuple[float, float]]:
        """
        Mode simulation pour developpement sans modele.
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
    
    def draw_pose(self, frame: np.ndarray, 
                  keypoints: Dict[str, Tuple[float, float]], 
                  color: Tuple[int, int, int] = (0, 255, 0)) -> np.ndarray:
        """
        Dessine le squelette sur la frame.
        
        Args:
            frame: Image BGR
            keypoints: Dictionnaire des keypoints
            color: Couleur (B, G, R)
        
        Returns:
            Frame avec squelette
        """
        frame_copy = frame.copy()
        
        # Connexions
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
        
        # Dessiner les lignes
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
        print("[MoveNetPose] Ressources liberees")


# Test unitaire
if __name__ == "__main__":
    print("Test du module MoveNetPose (mode simulation)")
    
    pose_detector = MoveNetPose()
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
                frame = pose_detector.draw_pose(frame, keypoints, color=(255, 0, 0))
            
            cv2.imshow('MoveNet Pose Test', frame)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    
    finally:
        cap.release()
        cv2.destroyAllWindows()
        pose_detector.close()
        print("Test termine")
