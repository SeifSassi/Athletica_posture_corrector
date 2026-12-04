"""
Script de test pour verifier l'installation de MediaPipe.
"""

print("Test d'installation MediaPipe\n")
print("=" * 50)

# Test 1: Import MediaPipe
print("\n[Test 1] Import de MediaPipe...")
try:
    import mediapipe as mp
    print("[OK] MediaPipe importe avec succes")
    print(f"  Version: {mp.__version__}")
except Exception as e:
    print(f"[ERROR] Erreur d'import: {e}")
    exit(1)

# Test 2: Acces a solutions
print("\n[Test 2] Acces a mp.solutions...")
try:
    solutions = mp.solutions
    print("[OK] mp.solutions accessible")
    print(f"  Attributs disponibles: {dir(solutions)[:5]}...")
except Exception as e:
    print(f"[ERROR] Erreur: {e}")
    exit(1)

# Test 3: Acces a pose
print("\n[Test 3] Acces a mp.solutions.pose...")
try:
    pose_module = mp.solutions.pose
    print("[OK] mp.solutions.pose accessible")
except Exception as e:
    print(f"[ERROR] Erreur: {e}")
    exit(1)

# Test 4: Initialisation de Pose
print("\n[Test 4] Initialisation de Pose...")
try:
    pose = pose_module.Pose(
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5
    )
    print("[OK] Pose initialise avec succes")
    pose.close()
except Exception as e:
    print(f"[ERROR] Erreur: {e}")
    exit(1)

print("\n" + "=" * 50)
print("[OK] Tous les tests MediaPipe ont reussi !")
print("\nMediaPipe est correctement installe et fonctionnel.")
