"""
Script de diagnostic pour MediaPipe
"""
import sys

print("=== Diagnostic MediaPipe ===\n")

# 1. Version Python
print(f"Python: {sys.version}")

# 2. Import MediaPipe
try:
    import mediapipe as mp
    print(f"[OK] MediaPipe version: {mp.__version__}")
except Exception as e:
    print(f"[ERROR] Erreur import MediaPipe: {e}")
    exit(1)

# 3. Verifier les attributs
print(f"\nAttributs de MediaPipe:")
attrs = [attr for attr in dir(mp) if not attr.startswith('_')]
for attr in attrs[:10]:
    print(f"  - {attr}")

# 4. Tester solutions
try:
    print(f"\n[OK] Tentative d'acces a mp.solutions...")
    solutions = mp.solutions
    print(f"  Type: {type(solutions)}")
    sol_attrs = [attr for attr in dir(solutions) if not attr.startswith('_')]
    print(f"  Attributs solutions ({len(sol_attrs)}): {sol_attrs[:5]}...")
except Exception as e:
    print(f"[ERROR] Erreur mp.solutions: {e}")

# 5. Tester pose directement
try:
    print(f"\n[OK] Tentative d'acces a mp.solutions.pose...")
    pose_module = mp.solutions.pose
    print(f"  Type: {type(pose_module)}")
except Exception as e:
    print(f"[ERROR] Erreur mp.solutions.pose: {e}")

# 6. Test alternatif avec import direct
try:
    print(f"\n[OK] Test import alternatif...")
    from mediapipe.python.solutions import pose as mp_pose
    print(f"  Import direct reussi!")
    print(f"  Type: {type(mp_pose)}")
except Exception as e:
    print(f"[ERROR] Import direct echoue: {e}")

# 7. Initialisation
try:
    print(f"\n[OK] Test initialisation Pose...")
    pose = mp.solutions.pose.Pose(
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5
    )
    print(f"  Pose cree avec succes!")
    pose.close()
except Exception as e:
    print(f"[ERROR] Erreur initialisation: {e}")

print("\n=== Fin du diagnostic ===")
