"""
VirtuCoach - Point d'entree principal.
Architecture propre et generique.

Responsabilite: Coordonner les modules sans logique metier.
- Initialiser la camera
- Charger l'exercice depuis la base
- Lancer le moteur d'evaluation
- Faire tourner la boucle temps reel
"""

import cv2
import time
import sys
import os
from pathlib import Path
from typing import Optional

# Forcer l'encodage UTF-8 pour stdout/stderr sur Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Charger les variables d'environnement
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

# Ajouter le repertoire courant au PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Imports de l'infrastructure
from infrastructure.camera.camera_stream import CameraStream
from infrastructure.pose.pose_selector import PoseSelector
from infrastructure.database.exercise_repository import ExerciseRepository

# Imports du core (logique metier)
from core.evaluation_engine import EvaluationEngine

# Imports des services (interaction utilisateur)
from services.feedback_manager import FeedbackManager
from services.ui.exercise_menu import ExerciseMenu


class VirtuCoach:
    """
    Orchestrateur principal - Simple et propre.
    Relie les composants sans logique metier.
    """
    
    def __init__(self, exercise_name: str, video_path: Optional[str] = None):
        """
        Initialise VirtuCoach.
        
        Args:
            exercise_name: Nom de l'exercice a charger
            video_path: Chemin vers un fichier video (optionnel, sinon webcam)
        """
        print("=" * 60)
        print(f"VirtuCoach - {exercise_name}")
        if video_path:
            print(f"Mode: Analyse de video")
            print(f"Fichier: {video_path}")
        else:
            print(f"Mode: Temps reel (webcam)")
        print("=" * 60)
        
        self.exercise_name = exercise_name
        self.video_path = video_path
        
        # 1. Charger l'exercice depuis MongoDB
        print("\n[1/5] Chargement de l'exercice depuis MongoDB...")
        self.repository = ExerciseRepository()
        self.exercise_config = self.repository.get_exercise_by_name(exercise_name)
        
        if not self.exercise_config:
            raise ValueError(f"Exercice '{exercise_name}' non trouve dans MongoDB")
        
        # Charger les regles
        rule_ids = self.exercise_config.get('rule_ids', [])
        self.rules = [self.repository.get_rule_by_id(rid) for rid in rule_ids]
        self.rules = [r for r in self.rules if r is not None]
        
        print(f"  [OK] Exercice charge: {exercise_name}")
        print(f"  [OK] Regles chargees: {len(self.rules)}")
        
        # 2. Initialiser la camera ou video
        print(f"\n[2/5] Initialisation de la source video...")
        if video_path:
            self.camera = CameraStream(video_path=video_path)
        else:
            self.camera = CameraStream(camera_id=0, width=640, height=480)
        print("  [OK] Source video prete")
        
        # 3. Initialiser le modele de pose
        print("\n[3/5] Initialisation du modele de pose...")
        try:
            from infrastructure.pose.mediapipe_pose import MediaPipePose
            # EMA avec alpha=0.5 pour meilleure stabilite (50% previous + 50% current)
            self.pose_model = MediaPipePose(
                min_detection_confidence=0.7,
                min_tracking_confidence=0.5,
                smoothing_factor=0.5  # Plus stable, moins de vibrations
            )
            print("  [OK] MediaPipe charge avec lissage EMA (alpha=0.5)")
        except Exception as e:
            print(f"  [ERROR] Erreur: {e}")
            raise
        
        # 4. Initialiser le moteur d'evaluation (CORE)
        print("\n[4/5] Initialisation du moteur d'evaluation...")
        self.evaluation_engine = EvaluationEngine(
            exercise_config=self.exercise_config,
            rules=self.rules
        )
        
        # 5. Initialiser le feedback manager
        print("\n[5/5] Initialisation du feedback...")
        self.feedback_manager = FeedbackManager(exercise_name=exercise_name)
        print("  [OK] Feedback pret")
        
        # Variables d'etat
        self.is_running = False
        self.fps = 0.0
        self.frame_count = 0
        self.start_time = None
        
        print("\n[OK] Tous les composants sont initialises")
        print("=" * 60)
    
    def start(self):
        """Demarre la boucle principale."""
        # Demarrer la camera ou video
        if not self.camera.start():
            print("[ERROR] Impossible de demarrer la source video")
            return
        
        print(f"\n[VirtuCoach] Demarrage de {self.exercise_name}...")
        if self.video_path:
            print("Mode analyse video:")
            print("  - La video s'arretera automatiquement a la fin")
            print("  - Pause/Resume avec 'p'")
            print("  - Quitter avec 'q'")
        else:
            print("Mode temps reel:")
            print("  - 'q' pour quitter")
            print("  - 'p' pour pause/resume")
            print("  - 'r' pour reinitialiser les compteurs")
        print()
        
        self.is_running = True
        self.start_time = time.time()
        paused = False
        
        try:
            while self.is_running:
                # Verifier si la video est terminee
                if self.camera.is_video_ended():
                    print("\n[VirtuCoach] Video terminee!")
                    break
                
                # Lire la frame
                frame = self.camera.read()
                
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                # Gestion de la pause
                if paused:
                    cv2.putText(frame, "PAUSE - 'p' pour reprendre",
                              (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                    cv2.imshow(f"VirtuCoach - {self.exercise_name}", frame)
                    
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('p'):
                        paused = False
                    elif key == ord('q'):
                        break
                    continue
                
                # Traiter la frame
                result_frame = self._process_frame(frame)
                
                # Afficher la progression de la video (si mode video)
                if self.video_path:
                    current, total = self.camera.get_progress()
                    if total > 0:
                        progress_pct = (current / total) * 100
                        progress_text = f"Video: {current}/{total} ({progress_pct:.1f}%)"
                        cv2.putText(result_frame, progress_text, 
                                  (result_frame.shape[1] - 300, 30),
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
                
                # Afficher
                window_title = f"VirtuCoach - {self.exercise_name}"
                if self.video_path:
                    window_title += " - [VIDEO MODE]"
                cv2.imshow(window_title, result_frame)
                
                # Gestion des touches
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    print("\n[VirtuCoach] Arret demande")
                    break
                elif key == ord('p'):
                    paused = True
                    print("[VirtuCoach] Pause")
                elif key == ord('r'):
                    self.evaluation_engine.reset()
                    print("[VirtuCoach] Compteurs reinitialises")
                
                # Calcul FPS
                self.frame_count += 1
                if self.frame_count % 30 == 0:
                    elapsed = time.time() - self.start_time
                    self.fps = self.frame_count / elapsed
        
        except KeyboardInterrupt:
            print("\n[VirtuCoach] Interruption clavier")
        
        finally:
            self._cleanup()
    
    def _process_frame(self, frame):
        """
        Traite une frame complete.
        
        Args:
            frame: Image BGR
        
        Returns:
            Frame avec overlay
        """
        # 1. Detecter la pose
        keypoints = self.pose_model.process_frame(frame)
        
        if not keypoints:
            # Aucune pose detectee
            cv2.putText(frame, "Aucune pose detectee", (20, 40),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            return frame
        
        # 2. Evaluer avec le moteur (CORE)
        evaluation_result = self.evaluation_engine.evaluate_frame(keypoints)
        
        # 2.5 AFFICHER LES METRIQUES (DEBUG)
        metrics = evaluation_result.get('metrics', {})
        if metrics:
            print(f"\n[Frame {evaluation_result.get('frame_number', 0)}] Phase: {evaluation_result['phase']}")
            print("--- METRIQUES CALCULEES ---")
            
            # Angles principaux
            if 'knee_angle_avg' in metrics:
                print(f"  Genou (avg): {metrics['knee_angle_avg']:.1f}°")
            if 'elbow_angle_left' in metrics:
                print(f"  Coude gauche: {metrics['elbow_angle_left']:.1f}°")
            if 'elbow_angle_right' in metrics:
                print(f"  Coude droit: {metrics['elbow_angle_right']:.1f}°")
            if 'hip_angle' in metrics:
                print(f"  Hanche: {metrics['hip_angle']:.1f}°")
            if 'spine_angle' in metrics:
                print(f"  DOS (spine_angle): {metrics['spine_angle']:.1f}°")
            if 'neck_angle' in metrics:
                print(f"  Cou: {metrics['neck_angle']:.1f}°")
            
            # Distances
            if 'hand_distance' in metrics:
                print(f"  Distance mains: {metrics['hand_distance']:.3f}")
            if 'knee_distance' in metrics:
                print(f"  Distance genoux: {metrics['knee_distance']:.3f}")
            
            # Erreurs détectées
            if evaluation_result['evaluation']['errors']:
                print("  ERREURS:")
                for error in evaluation_result['evaluation']['errors']:
                    # Encoder les chaînes pour éviter les erreurs Unicode sur Windows
                    message_str = str(error['message']).encode('cp1252', errors='replace').decode('cp1252')
                    expected_str = str(error['expected']).encode('cp1252', errors='replace').decode('cp1252')
                    print(f"    - {message_str} (severity: {error['severity']})")
                    print(f"      Metrique: {error['metric']} = {error['value']:.1f}, Expected: {expected_str}")
        
        # 3. Afficher le feedback
        result_frame = self._render_feedback(
            frame,
            keypoints,
            evaluation_result
        )
        
        return result_frame
    
    def _render_feedback(self, frame, keypoints, evaluation_result):
        """
        Affiche le feedback sur la frame.
        
        Args:
            frame: Image BGR
            keypoints: Keypoints detectes
            evaluation_result: Resultat de l'evaluation
        
        Returns:
            Frame avec feedback
        """
        phase = evaluation_result['phase']
        rep_count = evaluation_result['rep_count']
        rep_correct = evaluation_result.get('rep_correct', 0)
        rep_incorrect = evaluation_result.get('rep_incorrect', 0)
        evaluation = evaluation_result['evaluation']
        rep_completed = evaluation_result['rep_completed']
        rep_was_correct = evaluation_result.get('rep_was_correct', True)  # Statut de la rep completee
        
        # Annoncer les erreurs en temps reel (feedback audio)
        # Le systeme anti-spam empechera la repetition excessive:
        # - Meme erreur annoncee max 1x par 5 secondes
        # - Toutes les erreurs sont annoncees (pas de limitation)
        # - Ordre priorise par severite (high > medium > low)
        if evaluation['errors']:
            self.feedback_manager.announce_errors(evaluation['errors'], phase=phase)
        
        # Dessiner le squelette
        is_correct = evaluation['passed']
        frame = self.feedback_manager.draw_skeleton(
            frame,
            keypoints,
            is_correct,
            phase=phase,
            errors=evaluation['errors']
        )
        
        # Afficher les informations
        y_offset = 30
        
        # Nom de l'exercice
        cv2.putText(frame, f"{self.exercise_name}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        y_offset += 30
        
        # Phase
        cv2.putText(frame, f"Phase: {phase.upper()}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
        y_offset += 30
        
        # Repetitions TOTALES
        cv2.putText(frame, f"Total: {rep_count}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        y_offset += 30
        
        # Repetitions CORRECTES (vert)
        cv2.putText(frame, f"Correct: {rep_correct}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        y_offset += 30
        
        # Repetitions INCORRECTES (rouge)
        cv2.putText(frame, f"Incorrect: {rep_incorrect}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        y_offset += 30
        
        # Etat actuel (CORRECT/INCORRECT)
        status = "CORRECT" if is_correct else "INCORRECT"
        status_color = (0, 255, 0) if is_correct else (0, 0, 255)
        cv2.putText(frame, status, (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
        y_offset += 30
        
        # FPS
        cv2.putText(frame, f"FPS: {self.fps:.1f}", (10, y_offset),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        
        # Afficher les erreurs
        if evaluation['errors']:
            y_err = frame.shape[0] - 20
            for error in evaluation['errors'][:3]:  # Max 3 erreurs
                cv2.putText(frame, f"! {error['message']}", (10, y_err),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
                y_err -= 25
        
        # Notification de repetition completee
        if rep_completed:
            completion_text = "REP CORRECT!" if rep_was_correct else "REP INCORRECT!"
            completion_color = (0, 255, 0) if rep_was_correct else (0, 0, 255)
            cv2.putText(frame, completion_text, (frame.shape[1]//2 - 150, frame.shape[0]//2),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.0, completion_color, 3)
            
            # Feedback vocal pour les repetitions
            if rep_was_correct:
                self.feedback_manager.play_audio_feedback(f"Repetition {rep_count}, correcte")
            else:
                self.feedback_manager.play_audio_feedback(f"Repetition {rep_count}, incorrecte")
        
        return frame
    
    def _cleanup(self):
        """Nettoyage des ressources."""
        print("\n[Nettoyage]")
        
        # Arreter la camera
        if self.camera:
            self.camera.stop()
            print("  [OK] Camera arretee")
        
        # Fermer les fenetres
        cv2.destroyAllWindows()
        print("  [OK] Fenetres fermees")
        
        # Afficher les statistiques
        stats = self.evaluation_engine.get_statistics()
        print("\n[Statistiques]")
        print(f"  Exercice: {stats['exercise']}")
        print(f"  Frames traitees: {stats['total_frames']}")
        print(f"  Repetitions: {stats['total_reps']}")
        print(f"  Taux de succes: {stats['success_rate']:.1f}%")
        
        print("\n[OK] VirtuCoach arrete proprement")
        print("=" * 60)


def main():
    """
    Point d'entree du programme.
    Lance un menu graphique dans l'application pour choisir l'exercice.
    
    Usage:
        python main.py                          # Lance avec menu graphique + webcam
        python main.py --video video.mp4        # Analyse une video
        python main.py Squat --video video.mp4  # Exercice specifique avec video
    """
    import argparse
    
    # Parser les arguments CLI
    parser = argparse.ArgumentParser(description='VirtuCoach - Analyse d\'exercices sportifs')
    parser.add_argument('exercise', nargs='?', help='Nom de l\'exercice (optionnel, sinon menu)')
    parser.add_argument('--video', '-v', help='Chemin vers un fichier video a analyser')
    parser.add_argument('--list', '-l', action='store_true', help='Lister les exercices disponibles')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("VirtuCoach - Systeme d'Analyse d'Exercices")
    if args.video:
        print("Mode: Analyse de video")
    else:
        print("Mode: Temps reel (webcam)")
    print("=" * 60)
    
    # Verifier la connexion MongoDB
    try:
        from infrastructure.database.mongo_client import get_db_client
        client = get_db_client()
        if not client.is_connected():
            print("\n[ERROR] Erreur: Impossible de se connecter a MongoDB")
            print("\nAssurez-vous que:")
            print("  1. MongoDB est demarre (net start MongoDB sous Windows)")
            print("  2. Les donnees sont migrees : python scripts/migrate_all_exercises.py")
            input("\nAppuyez sur Entree pour quitter...")
            return
        print("[OK] MongoDB connecte")
    except Exception as e:
        print(f"\n[ERROR] Erreur MongoDB: {e}")
        print("\nAssurez-vous que:")
        print("  1. MongoDB est installe et demarre")
        print("  2. Les donnees sont migrees : python scripts/migrate_all_exercises.py")
        input("\nAppuyez sur Entree pour quitter...")
        return
    
    # Charger les exercices
    from infrastructure.database.exercise_repository import ExerciseRepository
    repo = ExerciseRepository()
    exercises = repo.get_all_exercises()
    
    if not exercises:
        print("\n[ERROR] Aucun exercice trouve dans MongoDB")
        print("\nVeuillez d'abord:")
        print("  1. Migrer les donnees: python scripts/migrate_all_exercises.py")
        print("  2. Ajouter des exercices: python scripts/add_example_exercises.py")
        input("\nAppuyez sur Entree pour quitter...")
        return
    
    print(f"[OK] {len(exercises)} exercice(s) disponible(s)")
    
    # Option --list
    if args.list:
        print("\n" + "=" * 60)
        print("EXERCICES DISPONIBLES")
        print("=" * 60)
        for i, ex in enumerate(exercises, 1):
            print(f"\n{i}. {ex.get('name', 'Unknown')}")
            print(f"   Famille: {ex.get('family', 'N/A')}")
            print(f"   Type: {ex.get('movement_type', 'N/A')}")
            print(f"   Phases: {len(ex.get('phases', []))}")
        print("\n" + "=" * 60)
        return
    
    # Verifier le fichier video si specifie
    if args.video:
        video_path = args.video
        if not os.path.exists(video_path):
            print(f"\n[ERROR] Fichier video non trouve: {video_path}")
            return
        print(f"[OK] Fichier video trouve: {video_path}")
    else:
        video_path = None
    
    # Determiner l'exercice
    if args.exercise:
        # Exercice specifie en CLI
        exercise_name = args.exercise
        print(f"[OK] Exercice selectionne: {exercise_name}")
    else:
        # Afficher le menu graphique
        menu = ExerciseMenu(exercises)
        exercise_name = menu.show()
        
        if exercise_name is None:
            print("\n👋 Au revoir!")
            return  # L'utilisateur a annule
    
    print("\n[Configuration]")
    print("  Mode: MongoDB Generique")
    print(f"  Exercice: {exercise_name}")
    if video_path:
        print(f"  Source: Video - {video_path}")
    else:
        print(f"  Source: Webcam temps reel")
    print("  [OK] Demarrage de l'analyse...")
    
    # Creer et demarrer VirtuCoach
    try:
        virtucoach = VirtuCoach(exercise_name=exercise_name, video_path=video_path)
        virtucoach.start()
    except Exception as e:
        print(f"\n[ERROR] Erreur lors du demarrage: {e}")
        import traceback
        traceback.print_exc()
        input("\nAppuyez sur Entree pour quitter...")


if __name__ == "__main__":
    main()
