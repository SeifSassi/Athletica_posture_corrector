"""
Module de capture video webcam pour VirtuCoach.
Responsabilite: Fournir les frames en temps reel sans traitement ML.
"""

import cv2
import threading
import time
from typing import Optional, Tuple
import numpy as np


class CameraStream:
    """
    Gere le flux video de la webcam en temps reel ou depuis un fichier video.
    Utilise le threading pour optimiser les performances.
    """
    
    def __init__(self, camera_id: int = 0, width: int = 640, height: int = 480, video_path: Optional[str] = None):
        """
        Initialise le flux camera ou video.
        
        Args:
            camera_id: ID de la camera (0 pour la webcam par defaut)
            width: Largeur de la frame
            height: Hauteur de la frame
            video_path: Chemin vers un fichier video (si None, utilise la webcam)
        """
        self.camera_id = camera_id
        self.width = width
        self.height = height
        self.video_path = video_path
        self.is_video_file = video_path is not None
        
        self.cap = None
        self.frame = None
        self.is_running = False
        self.lock = threading.Lock()
        self.thread = None
        
        # Informations video (pour fichiers)
        self.total_frames = 0
        self.current_frame_num = 0
        self.fps = 30.0
        self.video_ended = False
        
    def start(self) -> bool:
        """
        Demarre le flux camera ou video.
        
        Returns:
            True si la camera/video a demarre avec succes
        """
        if self.is_running:
            print("[CameraStream] Deja en cours d'execution")
            return True
        
        # Ouvrir la source (camera ou video)
        if self.is_video_file:
            print(f"[CameraStream] Ouverture du fichier video: {self.video_path}")
            self.cap = cv2.VideoCapture(self.video_path)
            
            if not self.cap.isOpened():
                print(f"[CameraStream] Erreur: Impossible d'ouvrir le fichier video {self.video_path}")
                return False
            
            # Recuperer les informations de la video
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
            actual_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            print(f"[CameraStream] Video chargee: {actual_width}x{actual_height}")
            print(f"[CameraStream] FPS: {self.fps:.1f}, Frames: {self.total_frames}")
            print(f"[CameraStream] Duree: {self.total_frames/self.fps:.1f}s")
        else:
            print(f"[CameraStream] Ouverture de la webcam ID: {self.camera_id}")
            self.cap = cv2.VideoCapture(self.camera_id)
            
            if not self.cap.isOpened():
                print(f"[CameraStream] Erreur: Impossible d'ouvrir la camera {self.camera_id}")
                return False
            
            # Configurer la resolution
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            
            # Verifier la resolution effective
            actual_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            print(f"[CameraStream] Camera initialisee: {actual_width}x{actual_height}")
        
        # Demarrer le thread de capture (seulement pour webcam)
        self.is_running = True
        self.video_ended = False
        
        if not self.is_video_file:
            # Webcam : utiliser un thread pour capture continue
            self.thread = threading.Thread(target=self._update_frame, daemon=True)
            self.thread.start()
        # Video : pas de thread, lecture synchrone dans read()
        
        return True
    
    def _update_frame(self):
        """
        Thread interne pour capturer les frames en continu.
        """
        while self.is_running:
            ret, frame = self.cap.read()
            
            if ret:
                with self.lock:
                    self.frame = frame
                    if self.is_video_file:
                        self.current_frame_num += 1
            else:
                if self.is_video_file:
                    # Fin de la video
                    print("[CameraStream] Fin de la video atteinte")
                    self.video_ended = True
                    self.is_running = False
                else:
                    print("[CameraStream] Erreur de lecture de frame")
                    time.sleep(0.01)
    
    def read(self) -> Optional[np.ndarray]:
        """
        Lit la derniere frame capturee.
        
        Returns:
            Frame (numpy array) ou None si aucune frame disponible
        """
        if self.is_video_file:
            # Video: lecture synchrone directe
            ret, frame = self.cap.read()
            if ret:
                with self.lock:
                    self.current_frame_num += 1
                return frame
            else:
                # Fin de la video
                with self.lock:
                    self.video_ended = True
                return None
        else:
            # Webcam: lecture depuis le cache du thread
            with self.lock:
                return self.frame.copy() if self.frame is not None else None
    
    def get_frame_size(self) -> Tuple[int, int]:
        """
        Retourne la taille de la frame (largeur, hauteur).
        
        Returns:
            Tuple (width, height)
        """
        if self.cap is not None and self.cap.isOpened():
            width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            return width, height
        return self.width, self.height
    
    def stop(self):
        """
        Arrete le flux camera et libere les ressources.
        """
        if not self.is_running:
            return
        
        print("[CameraStream] Arret du flux camera...")
        self.is_running = False
        
        # Attendre la fin du thread
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        
        # Liberer la camera
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        
        print("[CameraStream] Flux camera arrete")
    
    def is_active(self) -> bool:
        """
        Verifie si le flux camera est actif.
        
        Returns:
            True si le flux est actif
        """
        return self.is_running and self.cap is not None and self.cap.isOpened()
    
    def get_progress(self) -> Tuple[int, int]:
        """
        Retourne la progression de la video (pour les fichiers video uniquement).
        
        Returns:
            Tuple (frame_actuelle, total_frames) ou (0, 0) si webcam
        """
        if self.is_video_file:
            return self.current_frame_num, self.total_frames
        return 0, 0
    
    def is_video_ended(self) -> bool:
        """
        Verifie si la video est terminee (pour les fichiers video uniquement).
        
        Returns:
            True si la video est terminee
        """
        return self.is_video_file and self.video_ended
    
    def __del__(self):
        """
        Destructeur pour s'assurer que les ressources sont liberees.
        """
        self.stop()


# Test unitaire du module
if __name__ == "__main__":
    print("Test du module CameraStream")
    
    stream = CameraStream()
    
    if not stream.start():
        print("Impossible de demarrer la camera")
        exit(1)
    
    print("Camera demarree. Appuyez sur 'q' pour quitter.")
    
    try:
        while True:
            frame = stream.read()
            
            if frame is not None:
                # Afficher la frame
                cv2.imshow("CameraStream Test", frame)
                
                # Quitter avec 'q'
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            else:
                time.sleep(0.01)
    
    finally:
        stream.stop()
        cv2.destroyAllWindows()
        print("Test termine")
