"""
Rule Engine - Moteur d'application des regles.
Responsabilite: Appliquer dynamiquement les regles de validation depuis MongoDB.
Logique pure, configurable et extensible.
"""

from typing import Dict, List, Optional, Any


class RuleEngine:
    """
    Moteur d'application des regles generique.
    Applique les regles de validation selon la phase et les metriques.
    """
    
    def __init__(self, rules: List[Dict]):
        """
        Initialise le moteur de regles.
        
        Args:
            rules: Liste des regles depuis MongoDB
                Chaque regle contient:
                - applies_to: {phase: str, side: str}
                - checks: [{metric: str, op: str, threshold: float, message_fail: str}]
                - severity: str ('low', 'medium', 'high')
        """
        self.rules = rules
        self.active_rules_count = len(rules)
        print(f"[RuleEngine] Initialise avec {self.active_rules_count} regles")
    
    def evaluate(self, 
                 metrics: Dict[str, float],
                 phase: str) -> Dict[str, Any]:
        """
        Evalue toutes les regles applicables pour la phase actuelle.
        
        Args:
            metrics: Dictionnaire des metriques calculees
            phase: Phase actuelle de l'exercice
        
        Returns:
            Dictionnaire avec resultats de l'evaluation:
            {
                'passed': bool,
                'errors': List[Dict],
                'warnings': List[Dict],
                'score': float (0-100)
            }
        """
        errors = []
        warnings = []
        
        # Filtrer les regles applicables a cette phase
        applicable_rules = self._get_applicable_rules(phase)
        
        if not applicable_rules:
            return {
                'passed': True,
                'errors': [],
                'warnings': []
            }
        
        # Evaluer chaque regle applicable
        # LOGIQUE BINAIRE: Si UNE SEULE regle est violee → INCORRECT
        
        for rule in applicable_rules:
            checks = rule.get('checks', [])
            severity = rule.get('severity', 'medium')
            
            for check in checks:
                result = self._evaluate_check(check, metrics)
                
                if not result['passed']:
                    # Ajouter l'erreur ou l'avertissement
                    issue = {
                        'message': check.get('message_fail', 'Erreur detectee'),
                        'metric': check.get('metric'),
                        'value': result.get('actual_value'),
                        'expected': self._format_expectation(check),
                        'severity': severity
                    }
                    
                    if severity == 'high':
                        errors.append(issue)
                    else:
                        warnings.append(issue)
        
        # Evaluation binaire: incorrect si UNE seule regle a echoue
        is_correct = len(errors) == 0
        
        return {
            'passed': is_correct,
            'errors': errors,
            'warnings': warnings
        }
    
    def _get_applicable_rules(self, phase: str) -> List[Dict]:
        """
        Filtre les regles applicables a la phase actuelle.
        
        Args:
            phase: Phase actuelle
        
        Returns:
            Liste des regles applicables
        """
        applicable = []
        
        for rule in self.rules:
            applies_to = rule.get('applies_to', {})
            rule_phase = applies_to.get('phase')
            
            # Regle applicable si:
            # - phase est None (applicable a toutes les phases)
            # - phase correspond exactement
            if rule_phase is None or rule_phase == phase:
                applicable.append(rule)
        
        return applicable
    
    def _evaluate_check(self, check: Dict, metrics: Dict[str, float]) -> Dict:
        """
        Evalue un check individuel.
        
        Args:
            check: Check a evaluer {metric, op, threshold, message_fail}
            metrics: Metriques calculees
        
        Returns:
            Resultat du check {passed: bool, actual_value: float}
        """
        metric_name = check.get('metric')
        operator = check.get('op')
        threshold = check.get('threshold')
        
        # Recuperer la valeur de la metrique
        if metric_name not in metrics:
            return {'passed': True, 'actual_value': None}  # Metrique non disponible = pass
        
        actual_value = metrics[metric_name]
        
        # Appliquer l'operateur
        passed = self._apply_operator(actual_value, operator, threshold)
        
        return {
            'passed': passed,
            'actual_value': actual_value
        }
    
    def _apply_operator(self, value: float, operator: str, threshold: float) -> bool:
        """
        Applique un operateur de comparaison.
        
        Args:
            value: Valeur actuelle
            operator: Operateur ('>=' , '<=', '>', '<', '==', '!=')
            threshold: Valeur seuil
        
        Returns:
            True si la condition est satisfaite
        """
        if operator == '>=':
            return value >= threshold
        elif operator == '<=':
            return value <= threshold
        elif operator == '>':
            return value > threshold
        elif operator == '<':
            return value < threshold
        elif operator == '==':
            return abs(value - threshold) < 0.1  # Tolerance pour les floats
        elif operator == '!=':
            return abs(value - threshold) >= 0.1
        else:
            return True  # Operateur inconnu = pass
    
    def _format_expectation(self, check: Dict) -> str:
        """
        Formate l'attente d'un check pour l'affichage.
        
        Args:
            check: Check contenant metric, op, threshold
        
        Returns:
            String formatee (ex: "knee_angle >= 160")
        """
        metric = check.get('metric', '')
        op = check.get('op', '')
        threshold = check.get('threshold', 0)
        
        return f"{metric} {op} {threshold}"
    
    def get_required_metrics(self) -> List[str]:
        """
        Extrait la liste de toutes les métriques nécessaires pour évaluer les règles.
        Utilisé pour optimiser le calcul des métriques (ne calculer que ce qui est nécessaire).
        
        Returns:
            Liste unique des noms de métriques requises
        """
        required_metrics = set()
        
        for rule in self.rules:
            checks = rule.get('checks', [])
            for check in checks:
                metric_name = check.get('metric')
                if metric_name:
                    required_metrics.add(metric_name)
        
        return list(required_metrics)
    
    def get_rules_summary(self) -> Dict:
        """
        Retourne un resume des regles chargees.
        
        Returns:
            Statistiques sur les regles
        """
        phases = {}
        severities = {'low': 0, 'medium': 0, 'high': 0}
        
        for rule in self.rules:
            phase = rule.get('applies_to', {}).get('phase', 'all')
            severity = rule.get('severity', 'medium')
            
            phases[phase] = phases.get(phase, 0) + 1
            severities[severity] += 1
        
        return {
            'total_rules': len(self.rules),
            'by_phase': phases,
            'by_severity': severities
        }
