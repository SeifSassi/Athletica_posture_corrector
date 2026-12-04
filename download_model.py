"""
Script pour telecharger le modele MediaPipe Pose automatiquement.
"""

import os
import urllib.request
import sys

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task"
MODEL_DIR = "models"
MODEL_NAME = "pose_landmarker_heavy.task"

def download_model():
    """Telecharge le modele MediaPipe Pose."""
    
    # Creer le repertoire models s'il n'existe pas
    if not os.path.exists(MODEL_DIR):
        os.makedirs(MODEL_DIR)
        print(f"[OK] Repertoire '{MODEL_DIR}' cree")
    
    model_path = os.path.join(MODEL_DIR, MODEL_NAME)
    
    # Verifier si le modele existe deja
    if os.path.exists(model_path):
        file_size = os.path.getsize(model_path) / (1024 * 1024)  # MB
        print(f"[OK] Modele deja telecharge: {model_path} ({file_size:.1f} MB)")
        return model_path
    
    # Telecharger le modele
    print(f"Telechargement du modele MediaPipe Pose...")
    print(f"URL: {MODEL_URL}")
    print(f"Destination: {model_path}")
    print("Cela peut prendre quelques minutes...\n")
    
    try:
        def progress_callback(block_num, block_size, total_size):
            downloaded = block_num * block_size
            if total_size > 0:
                percent = min(100, downloaded * 100 / total_size)
                mb_downloaded = downloaded / (1024 * 1024)
                mb_total = total_size / (1024 * 1024)
                sys.stdout.write(f"\r  Progression: {percent:.1f}% ({mb_downloaded:.1f}/{mb_total:.1f} MB)")
                sys.stdout.flush()
        
        urllib.request.urlretrieve(MODEL_URL, model_path, progress_callback)
        print(f"\n\n[OK] Modele telecharge avec succes: {model_path}")
        
        file_size = os.path.getsize(model_path) / (1024 * 1024)
        print(f"  Taille: {file_size:.1f} MB")
        
        return model_path
    
    except Exception as e:
        print(f"\n[ERROR] Erreur lors du telechargement: {e}")
        if os.path.exists(model_path):
            os.remove(model_path)
        return None

if __name__ == "__main__":
    print("=" * 60)
    print("Telechargement du modele MediaPipe Pose")
    print("=" * 60)
    print()
    
    model_path = download_model()
    
    if model_path:
        print("\n" + "=" * 60)
        print("[OK] Pret a utiliser!")
        print("=" * 60)
        print(f"\nChemin du modele: {os.path.abspath(model_path)}")
        print("\nVous pouvez maintenant lancer: python main.py")
    else:
        print("\n" + "=" * 60)
        print("[ERROR] Echec du telechargement")
        print("=" * 60)
        sys.exit(1)
