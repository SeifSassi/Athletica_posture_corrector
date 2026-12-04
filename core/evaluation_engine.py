"""
Evaluation Engine - Moteur d'evaluation principal.
Responsabilite: Orchestrer tous les composants core pour evaluer un exercice.
C'est le chef d'orchestre du systeme.
"""

from typing import Dict, List, Tuple, Optional, Any
from core.metric_engine import MetricEngine
from core.phase_detector import PhaseDetector
from core.rep_counter import RepCounter
from core.rule_engine import RuleEngine


class EvaluationEngine:
    """
    Moteur d'evaluation principal.
    Coordonne tous les composants core:
    - MetricEngine (calcul des metriques)
    - PhaseDetector (detection de phase)
    - RepCounter (comptage des repetitions)
    - RuleEngine (application des regles)
    """
    
    def __init__(self, exercise_config: Dict, rules: List[Dict]):
        """
        Initialise le moteur d'evaluation.
        
        Args:
            exercise_config: Configuration de l'exercice depuis MongoDB
            rules: Liste des regles depuis MongoDB
        """
        self.exercise_config = exercise_config
        self.exercise_name = exercise_config.get('name', 'Exercise')
        
        # Initialiser les composants
        self.metric_engine = MetricEngine()
        self.phase_detector = PhaseDetector(exercise_config, rules)
        self.rep_counter = RepCounter(exercise_config, rules)
        self.rule_engine = RuleEngine(rules)
        
        # Optimisation: Calculer une seule fois les métriques nécessaires
        self.required_metrics = self._compute_required_metrics()
        
        # Etat de l'evaluation
        self.current_metrics = {}
        self.current_phase = 'stand'
        self.current_evaluation = {}
        
        # Statistiques
        self.frame_count = 0
        self.error_count = 0
        
        print(f"\n[EvaluationEngine] ===== INITIALISE =====")
        print(f"  Exercice: {self.exercise_name}")
        print(f"  Articulation principale: {exercise_config.get('primary_joint')}")
        print(f"  Regles chargees: {len(rules)}")
        print(f"  Metriques optimisees: {len(self.required_metrics)} (au lieu de toutes)")
        print(f"  Metriques requises: {', '.join(sorted(self.required_metrics))}")
        print("=" * 50)
    
    def _compute_required_metrics(self) -> List[str]:
        """
        Calcule la liste des métriques nécessaires pour cet exercice.
        Combine les métriques des règles + celles pour la détection de phase.
        
        Returns:
            Liste unique des métriques nécessaires
        """
        required = set()
        
        # Métriques pour les règles
        required.update(self.rule_engine.get_required_metrics())
        
        # Métriques pour la détection de phase
        required.update(self.phase_detector.get_required_metrics())
        if hasattr(self.rep_counter, 'get_required_metrics'):
            required.update(self.rep_counter.get_required_metrics())
        
        return list(required)
    
    def evaluate_frame(self, keypoints: Dict[str, Tuple[float, float]]) -> Dict[str, Any]:
        """
        Evalue une frame complete.
        
        Args:
            keypoints: Dictionnaire {nom_joint: (x, y)}
        
        Returns:
            Resultat complet de l'evaluation:
            {
                'metrics': Dict[str, float],
                'phase': str,
                'rep_count': int,
                'evaluation': {
                    'passed': bool,
                    'errors': List,
                    'warnings': List,
                    'score': float
                },
                'rep_completed': bool
            }
        """
        self.frame_count += 1
        
        # 1. Calculer UNIQUEMENT les metriques necessaires (OPTIMISATION)
        # Au lieu de compute_all_metrics(), on calcule seulement ce qui est requis
        metrics = self.metric_engine.compute_metrics(keypoints, self.required_metrics)
        self.current_metrics = metrics
        
        if not metrics:
            return self._create_empty_result()
        
        # 2. Detecter la phase
        phase = self.phase_detector.detect_phase(metrics)
        self.current_phase = phase
        
        # 4. Appliquer les regles AVANT le comptage
        evaluation = self.rule_engine.evaluate(metrics, phase)
        self.current_evaluation = evaluation
        is_correct = evaluation['passed']
        
        # 3. Mettre a jour le compteur de repetitions (avec is_correct)
        rep_completed, rep_was_correct = self.rep_counter.update(phase, is_correct, metrics)
        rep_count = self.rep_counter.get_count()
        rep_correct = self.rep_counter.get_correct_count()
        rep_incorrect = self.rep_counter.get_incorrect_count()
        
        # Compter les erreurs
        if not is_correct:
            self.error_count += 1
        
        # 5. Assembler le resultat
        result = {
            'metrics': metrics,
            'phase': phase,
            'rep_count': rep_count,
            'rep_correct': rep_correct,
            'rep_incorrect': rep_incorrect,
            'evaluation': evaluation,
            'rep_completed': rep_completed,
            'rep_was_correct': rep_was_correct,  # NOUVEAU: statut de la rep completee
            'frame_number': self.frame_count
        }
        
        return result
    
    def _create_empty_result(self) -> Dict[str, Any]:
        """
        Cree un resultat vide en cas d'absence de keypoints.
        
        Returns:
            Resultat vide
        """
        return {
            'metrics': {},
            'phase': self.current_phase,
            'rep_count': self.rep_counter.get_count(),
            'rep_correct': self.rep_counter.get_correct_count(),
            'rep_incorrect': self.rep_counter.get_incorrect_count(),
            'evaluation': {
                'passed': True,
                'errors': [],
                'warnings': []
            },
            'rep_completed': False,
            'rep_was_correct': False,
            'frame_number': self.frame_count
        }
    
    def get_current_state(self) -> Dict[str, Any]:
        """
        Retourne l'etat actuel du moteur.
        
        Returns:
            Etat complet du moteur
        """
        return {
            'exercise': self.exercise_name,
            'frame_count': self.frame_count,
            'rep_count': self.rep_counter.get_count(),
            'current_phase': self.current_phase,
            'current_metrics': self.current_metrics,
            'current_evaluation': self.current_evaluation,
            'error_count': self.error_count
        }
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Calcule et retourne les statistiques globales.
        
        Returns:
            Statistiques de la session
        """
        rep_count = self.rep_counter.get_count()
        error_rate = (self.error_count / self.frame_count * 100) if self.frame_count > 0 else 0
        
        return {
            'exercise': self.exercise_name,
            'total_frames': self.frame_count,
            'total_reps': rep_count,
            'error_count': self.error_count,
            'error_rate': error_rate,
            'success_rate': 100 - error_rate
        }
    
    def reset(self):
        """Reinitialise le moteur d'evaluation."""
        self.metric_engine.clear_cache()
        self.phase_detector.reset()
        self.rep_counter.reset()
        
        self.current_metrics = {}
        self.current_phase = 'stand'
        self.current_evaluation = {}
        self.frame_count = 0
        self.error_count = 0
        
        print(f"[EvaluationEngine] Reinitialise")
    
    def get_info(self) -> Dict[str, Any]:
        """
        Retourne les informations du moteur.
        
        Returns:
            Informations de configuration
        """
        return {
            'exercise': self.exercise_name,
            'primary_joint': self.exercise_config.get('primary_joint'),
            'phase_config': self.exercise_config.get('phase_config'),
            'rule_summary': self.rule_engine.get_rules_summary(),
            'phases_available': [p.get('name') for p in self.exercise_config.get('phases', [])]
        }
