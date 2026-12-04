"""
Core - Cœur logique du systeme VirtuCoach.
Contient toute la logique metier pure, sans dependances externes.
"""

from core.evaluation_engine import EvaluationEngine
from core.metric_engine import MetricEngine
from core.phase_detector import PhaseDetector
from core.rep_counter import RepCounter
from core.rule_engine import RuleEngine

__all__ = [
    'EvaluationEngine',
    'MetricEngine',
    'PhaseDetector',
    'RepCounter',
    'RuleEngine'
]
