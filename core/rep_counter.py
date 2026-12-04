"""
Rep Counter - Compteur de repetitions.
Responsabilite: Compter les repetitions completes basees sur les transitions de phase.
Logique pure, simple et efficace.
"""

from typing import Dict, List, Optional


class RepCounter:
    """
    Compteur de repetitions generique.
    Compte une repetition lorsqu'un cycle complet de phases est termine.
    """
    
    def __init__(self, exercise_config: Dict, rules: List[Dict] = None):
        """
        Initialise le compteur de repetitions.
        
        Args:
            exercise_config: Configuration de l'exercice depuis MongoDB
            rules: Liste des règles (pour extraire les phases spécifiques)
        """
        self.exercise_config = exercise_config
        self.exercise_name = exercise_config.get('name', 'Exercise')
        self.is_squat = self.exercise_name.strip().lower() == 'squat'
        normalized_name = self.exercise_name.strip().lower().replace('_', ' ')
        self.is_standard_pushup = normalized_name in {'standard push-up', 'standard push up'}
        phase_config = self.exercise_config.get('phase_config', {})
        camera_orientation = str(self.exercise_config.get('camera_orientation', '')).strip().lower()
        self.is_side_view = camera_orientation == 'side'
        
        # Extraire les phases uniques depuis les règles
        self.custom_phases = self._extract_phases_from_rules(rules)
        self.use_custom_phases = len(self.custom_phases) > 0 and not self._has_generic_phases()
        
        # Etat du compteur
        self.rep_count = 0
        self.rep_correct = 0     # Compteur de repetitions CORRECTES
        self.rep_incorrect = 0   # Compteur de repetitions INCORRECTES
        self.current_phase = None
        self.last_phase = None
        self.phase_sequence = []
        
        # Suivi de la qualite de la repetition actuelle
        self.current_rep_frame_count = 0       # Nombre total de frames dans la rep actuelle
        self.current_rep_error_count = 0       # Nombre de frames incorrectes dans la rep actuelle
        self.quality_threshold = 0.70          # Seuil: 70% de frames correctes = rep correcte
        
        # Etat du cycle de repetition
        self.has_reached_bottom = False        # A-t-on atteint 'bottom' dans le cycle actuel?
        self.has_reached_key_phase = False     # Pour phases personnalisées
        self.is_in_starting_position = True    # Est-on en position de depart?
        self.rep_started = False
        self.current_rep_key_phase_frames = 0
        # min_rep_frames: protection anti-faux comptage (>= 30 frames = ~1s à 30fps)
        configured_min_rep_frames = int(
            phase_config.get(
                'min_rep_frames',
                phase_config.get(
                    'pushup_min_rep_frames',
                    12 if self.is_squat or self.is_standard_pushup else 0,
                ),
            )
        )
        configured_min_phase_frames = int(
            phase_config.get(
                'min_phase_frames_per_rep',
                phase_config.get(
                    'pushup_min_bottom_frames',
                    1 if self.is_squat or self.is_standard_pushup else 0,
                ),
            )
        )
        if self.is_squat:
            self.min_rep_frames = max(18, min(configured_min_rep_frames, 24))
            self.min_phase_frames_per_rep = max(3, min(configured_min_phase_frames, 4))
        elif self.is_standard_pushup:
            self.min_rep_frames = max(8, configured_min_rep_frames)
            self.min_phase_frames_per_rep = max(1, configured_min_phase_frames)
        else:
            self.min_rep_frames = configured_min_rep_frames
            self.min_phase_frames_per_rep = configured_min_phase_frames
        
        # Configuration du cycle de repetition selon l'exercice
        if self.use_custom_phases and 'Hindu' in self.exercise_name:
            # Hindu Push-Up: pike_start -> glide_forward -> bottom_scoop -> cobra_end -> retour
            self.expected_sequence = ['pike_start', 'bottom_scoop', 'pike_start']
            self.key_phase = 'bottom_scoop'  # Phase clé à atteindre
            self.start_phase = 'pike_start'  # Phase de départ
        else:
            # Par défaut: stand -> down -> bottom -> up -> stand
            self.expected_sequence = ['stand', 'bottom', 'stand']  # Simplifiee
            self.key_phase = 'bottom'
            self.start_phase = 'stand'

        self.squat_start_visibility_min = float(
            phase_config.get('squat_start_visibility_min', phase_config.get('stand_visibility_min', 1.0))
        )
        self.squat_start_knee_min = float(
            phase_config.get(
                'squat_start_knee_min',
                max(150.0, float(phase_config.get('stand_threshold', 130.0)) + 10.0),
            )
        )
        self.squat_start_knee_max = max(
            float(phase_config.get('squat_start_knee_max', 181.0)),
            181.0,
        )
        self.squat_start_hip_min = float(
            phase_config.get(
                'squat_start_hip_min',
                max(145.0, float(phase_config.get('stand_hip_min', 135.0))),
            )
        )
        self.squat_start_spine_min = float(
            phase_config.get(
                'squat_start_spine_min',
                max(150.0, float(phase_config.get('stand_spine_min', 140.0))),
            )
        )
        self.squat_start_torso_ratio_min = float(
            phase_config.get('squat_start_torso_ratio_min', 0.86)
        )
        self.squat_start_torso_ratio_max = float(
            phase_config.get('squat_start_torso_ratio_max', 1.02 if self.is_side_view else 0.998)
        )
        self.squat_enforce_stance_width = bool(
            phase_config.get('squat_enforce_stance_width', not self.is_side_view)
        )
        self.squat_start_stance_width_ratio_min = float(
            phase_config.get('squat_start_stance_width_ratio_min', 0.70)
        )
        self.squat_start_stance_width_ratio_max = float(
            phase_config.get('squat_start_stance_width_ratio_max', 1.60)
        )
        if not self.squat_enforce_stance_width:
            self.squat_start_stance_width_ratio_min = 0.0
            self.squat_start_stance_width_ratio_max = 10.0

        self.squat_start_stability_knee_delta_max = float(
            phase_config.get('squat_start_stability_knee_delta_max', 3.0)
        )
        self.squat_start_stability_hip_delta_max = float(
            phase_config.get('squat_start_stability_hip_delta_max', 3.0)
        )
        self.squat_start_stability_spine_delta_max = float(
            phase_config.get('squat_start_stability_spine_delta_max', 3.0)
        )
        self.squat_start_stability_torso_ratio_delta_max = float(
            phase_config.get('squat_start_stability_torso_ratio_delta_max', 0.03)
        )
        self.squat_start_stability_stance_ratio_delta_max = float(
            phase_config.get('squat_start_stability_stance_ratio_delta_max', 0.08)
        )

        if self.is_side_view:
            self.squat_start_hip_min = min(self.squat_start_hip_min, 145.0)
            self.squat_start_spine_min = min(self.squat_start_spine_min, 145.0)
            self.squat_start_stability_knee_delta_max = max(
                self.squat_start_stability_knee_delta_max, 6.0
            )
            self.squat_start_stability_hip_delta_max = max(
                self.squat_start_stability_hip_delta_max, 6.0
            )
            self.squat_start_stability_spine_delta_max = max(
                self.squat_start_stability_spine_delta_max, 6.0
            )
            self.squat_start_stability_torso_ratio_delta_max = max(
                self.squat_start_stability_torso_ratio_delta_max, 0.06
            )

        self.squat_allow_in_motion_start = bool(
            phase_config.get('squat_allow_in_motion_start', False)
        )
        self.squat_in_motion_visibility_min = float(
            phase_config.get(
                'squat_in_motion_visibility_min',
                phase_config.get('in_motion_visibility_min', self.squat_start_visibility_min),
            )
        )
        self.squat_counter_ready_frames_required = max(
            5,
            int(
                phase_config.get(
                    'squat_counter_ready_frames_required',
                    phase_config.get('ready_frames_required', 5),
                )
            ),
        )
        self.squat_counter_final_frames_required = max(
            3,
            int(
                phase_config.get(
                    'squat_counter_final_frames_required',
                    phase_config.get('ready_frames_required', 3),
                )
            ),
        )
        self.squat_start_valid_grace_frames = max(
            4,
            int(phase_config.get('squat_start_valid_grace_frames', 8)),
        )
        self._prev_start_metrics: Optional[Dict[str, float]] = None
        self._squat_start_valid = False
        self._squat_start_ready_frames = 0
        self._squat_final_ready_frames = 0
        self._squat_start_invalid_frames = 0
        self._pushup_start_valid = False
        self._pushup_start_ready_frames = 0
        self._pushup_final_ready_frames = 0
        self._pushup_start_invalid_frames = 0
        self._pushup_initial_start_confirmed = False
        self._prev_pushup_start_metrics = None

        self.pushup_counter_ready_frames_required = max(
            1,
            int(
                phase_config.get(
                    'pushup_start_ready_frames_required',
                    phase_config.get('ready_frames_required', 5),
                )
            ),
        )
        self.pushup_counter_final_frames_required = max(
            1,
            int(
                phase_config.get(
                    'pushup_subsequent_ready_frames_required',
                    1,
                )
            ),
        )
        self.pushup_start_valid_grace_frames = max(
            2,
            int(phase_config.get('pushup_start_not_ready_frames_to_reset', 12)),
        )
        self._pushup_start_valid = False
        self._pushup_start_ready_frames = 0
        self._pushup_final_ready_frames = 0
        self._pushup_start_invalid_frames = 0
        self._pushup_initial_start_confirmed = False
        self._prev_pushup_start_metrics: Optional[Dict[str, float]] = None
        
        print(f"[RepCounter] Initialise pour: {self.exercise_name}")
        print(f"  Sequence attendue: {' -> '.join(self.expected_sequence)}")
        print(f"  Mode: Comptage CORRECT/INCORRECT")
        print(f"  Seuil de qualite: {self.quality_threshold*100:.0f}% de frames correctes")
        if self.use_custom_phases:
            print(f"  Phases personnalisées détectées: {self.custom_phases}")
    
    def _extract_phases_from_rules(self, rules: List[Dict]) -> List[str]:
        """
        Extrait les phases uniques depuis les règles.
        
        Args:
            rules: Liste des règles de l'exercice
        
        Returns:
            Liste des noms de phases uniques (excluant None/null)
        """
        if not rules:
            return []
        
        phases = set()
        for rule in rules:
            phase = rule.get('applies_to', {}).get('phase')
            if phase and phase != 'null':
                phases.add(phase)
        
        return sorted(list(phases))
    
    def _has_generic_phases(self) -> bool:
        """
        Vérifie si les phases sont génériques (stand, down, bottom, up).
        
        Returns:
            True si phases génériques, False si phases personnalisées
        """
        generic_phases = {'stand', 'down', 'bottom', 'up'}
        return any(phase in generic_phases for phase in self.custom_phases)
    
    def update(
        self,
        phase: str,
        is_correct: bool = True,
        metrics: Optional[Dict[str, float]] = None,
    ) -> tuple[bool, bool]:
        """
        Met a jour le compteur avec la phase actuelle et la qualite.
        
        Args:
            phase: Nom de la phase actuelle
            is_correct: True si la frame actuelle est correcte, False sinon
        
        Returns:
            Tuple (rep_completed, rep_was_correct):
            - rep_completed: True si une nouvelle repetition est comptee
            - rep_was_correct: True si la repetition etait correcte
        """
        self.last_phase = self.current_phase
        self.current_phase = phase

        if self.is_squat:
            return self._update_squat(is_correct, metrics)

        if self.is_standard_pushup:
            return self._update_standard_pushup(is_correct, metrics)
        
        # Compter les frames de la repetition actuelle
        self.current_rep_frame_count += 1
        if not is_correct:
            self.current_rep_error_count += 1
        
        # Detecter le changement de phase
        if self.last_phase != self.current_phase:
            self.phase_sequence.append(self.current_phase)
            
            # Verifier si on a complete une repetition
            if self._is_rep_completed():
                self.rep_count += 1
                
                # Calculer le taux de qualite de la repetition
                if self.current_rep_frame_count > 0:
                    correct_rate = 1.0 - (self.current_rep_error_count / self.current_rep_frame_count)
                    rep_was_correct = correct_rate >= self.quality_threshold
                else:
                    rep_was_correct = True
                
                # Incrementer le compteur correct ou incorrect
                if rep_was_correct:
                    self.rep_correct += 1
                else:
                    self.rep_incorrect += 1
                
                # Debug: afficher la qualite
                print(f"[RepCounter] Rep {self.rep_count}: {self.current_rep_frame_count} frames, "
                      f"{self.current_rep_error_count} erreurs ({correct_rate*100:.1f}% correct) => "
                      f"{'CORRECT' if rep_was_correct else 'INCORRECT'}")
                
                # Reinitialiser pour la prochaine repetition
                self.phase_sequence.clear()
                self.current_rep_frame_count = 0
                self.current_rep_error_count = 0
                self.has_reached_bottom = False
                self.has_reached_key_phase = False
                self.is_in_starting_position = True
                return (True, rep_was_correct)
        
        return (False, False)

    def _update_squat(
        self,
        is_correct: bool,
        metrics: Optional[Dict[str, float]],
    ) -> tuple[bool, bool]:
        """Met a jour le compteur Squat avec verrou strict de position initiale."""
        current = self.current_phase
        previous = self.last_phase

        start_valid = False
        if current == self.start_phase:
            # Au retour en stand (fin de rep), pas besoin de verifier la stabilite
            require_stability = not (self.rep_started and self.has_reached_key_phase)
            current_start_valid = self._is_squat_start_position_valid(
                metrics,
                require_stability=require_stability,
            )
            if self.rep_started and self.has_reached_key_phase:
                if current_start_valid:
                    self._squat_final_ready_frames += 1
                else:
                    self._squat_final_ready_frames = 0
                start_valid = (
                    self._squat_final_ready_frames
                    >= self.squat_counter_final_frames_required
                )
            else:
                if current_start_valid:
                    self._squat_start_ready_frames += 1
                    self._squat_start_invalid_frames = 0
                else:
                    self._squat_start_ready_frames = 0
                    if self._squat_start_valid:
                        self._squat_start_invalid_frames += 1
                        if (
                            self._squat_start_invalid_frames
                            > self.squat_start_valid_grace_frames
                        ):
                            self._squat_start_valid = False
                            self._squat_start_invalid_frames = 0

                if self._squat_start_ready_frames >= self.squat_counter_ready_frames_required:
                    self._squat_start_valid = True
                start_valid = self._squat_start_valid
        else:
            self._squat_final_ready_frames = 0

        if not self.rep_started:
            if current == self.start_phase:
                self.is_in_starting_position = self._squat_start_valid
                return (False, False)

            can_start = self._squat_start_valid or self._can_start_rep_in_motion(metrics)
            if not can_start:
                return (False, False)

            self.rep_started = True
            self.is_in_starting_position = False
            self.current_rep_frame_count = 0
            self.current_rep_error_count = 0
            self.current_rep_key_phase_frames = 0
            self.has_reached_bottom = False
            self.has_reached_key_phase = False
            self.phase_sequence = [self.start_phase, current]
            self._squat_start_valid = False
            self._squat_start_ready_frames = 0
            self._squat_start_invalid_frames = 0

        self.current_rep_frame_count += 1
        if not is_correct:
            self.current_rep_error_count += 1

        if current == self.key_phase:
            self.has_reached_key_phase = True
            self.has_reached_bottom = True
            self.current_rep_key_phase_frames += 1
            self.is_in_starting_position = False

        if previous != current and current not in self.phase_sequence[-1:]:
            self.phase_sequence.append(current)

        if current == self.start_phase and self.has_reached_key_phase and not self.is_in_starting_position:
            if not start_valid:
                return (False, False)

            if (
                self.current_rep_key_phase_frames < self.min_phase_frames_per_rep
            ):
                self._reset_current_rep_tracking()
                self._squat_start_valid = start_valid
                return (False, False)

            if self.current_rep_frame_count < self.min_rep_frames:
                return (False, False)

            return self._complete_current_rep(start_valid)

        if current == self.start_phase and start_valid and not self.has_reached_key_phase:
            self._reset_current_rep_tracking()
            self._squat_start_valid = start_valid

        return (False, False)

    def _update_standard_pushup(
        self,
        is_correct: bool,
        metrics: Optional[Dict[str, float]],
    ) -> tuple[bool, bool]:
        """Met a jour le compteur Standard Push-Up avec verrou de posture initiale."""
        current = self.current_phase
        previous = self.last_phase

        start_valid = False
        if current == self.start_phase:
            require_stability = not (self.rep_started and self.has_reached_key_phase)
            use_subsequent_thresholds = (
                self._pushup_initial_start_confirmed
                or (self.rep_started and self.has_reached_key_phase)
            )
            current_start_valid = self._is_standard_pushup_start_position_valid(
                metrics,
                require_stability=require_stability,
                use_subsequent_thresholds=use_subsequent_thresholds,
            )

            if self.rep_started and self.has_reached_key_phase:
                if current_start_valid:
                    self._pushup_final_ready_frames += 1
                else:
                    self._pushup_final_ready_frames = 0
                start_valid = (
                    self._pushup_final_ready_frames
                    >= self.pushup_counter_final_frames_required
                )
            else:
                if current_start_valid:
                    self._pushup_start_ready_frames += 1
                    self._pushup_start_invalid_frames = 0
                else:
                    self._pushup_start_ready_frames = 0
                    if self._pushup_start_valid:
                        self._pushup_start_invalid_frames += 1
                        if (
                            self._pushup_start_invalid_frames
                            > self.pushup_start_valid_grace_frames
                        ):
                            self._pushup_start_valid = False
                            self._pushup_start_invalid_frames = 0

                if self._pushup_start_ready_frames >= self.pushup_counter_ready_frames_required:
                    self._pushup_start_valid = True
                    self._pushup_initial_start_confirmed = True
                start_valid = self._pushup_start_valid
        else:
            self._pushup_final_ready_frames = 0

        if not self.rep_started:
            if current == self.start_phase:
                self.is_in_starting_position = self._pushup_start_valid
                return (False, False)

            if not self._pushup_start_valid:
                return (False, False)

            self.rep_started = True
            self.is_in_starting_position = False
            self.current_rep_frame_count = 0
            self.current_rep_error_count = 0
            self.current_rep_key_phase_frames = 0
            self.has_reached_bottom = False
            self.has_reached_key_phase = False
            self.phase_sequence = [self.start_phase, current]
            self._pushup_start_valid = False
            self._pushup_start_ready_frames = 0
            self._pushup_start_invalid_frames = 0

        self.current_rep_frame_count += 1
        if not is_correct:
            self.current_rep_error_count += 1

        if current == self.key_phase:
            if not self._is_standard_pushup_bottom_position_valid(metrics):
                return (False, False)
            self.has_reached_key_phase = True
            self.has_reached_bottom = True
            self.current_rep_key_phase_frames += 1
            self.is_in_starting_position = False

        if previous != current and current not in self.phase_sequence[-1:]:
            self.phase_sequence.append(current)

        if current == self.start_phase and self.has_reached_key_phase and not self.is_in_starting_position:
            if not start_valid:
                return (False, False)

            if self.current_rep_key_phase_frames < self.min_phase_frames_per_rep:
                self._reset_current_rep_tracking()
                self._pushup_start_valid = start_valid
                return (False, False)

            if self.current_rep_frame_count < self.min_rep_frames:
                return (False, False)

            return self._complete_current_rep(start_valid)

        if current == self.start_phase and start_valid and not self.has_reached_key_phase:
            self._reset_current_rep_tracking()
            self._pushup_start_valid = start_valid

        return (False, False)

    def _complete_current_rep(self, start_valid: bool = False) -> tuple[bool, bool]:
        """Compte la repetition actuelle et classe sa qualite."""
        self.rep_count += 1

        if self.current_rep_frame_count > 0:
            correct_rate = 1.0 - (self.current_rep_error_count / self.current_rep_frame_count)
            rep_was_correct = correct_rate >= self.quality_threshold
        else:
            correct_rate = 1.0
            rep_was_correct = True

        if rep_was_correct:
            self.rep_correct += 1
        else:
            self.rep_incorrect += 1

        print(f"[RepCounter] Rep {self.rep_count}: {self.current_rep_frame_count} frames, "
              f"{self.current_rep_error_count} erreurs ({correct_rate*100:.1f}% correct) => "
              f"{'CORRECT' if rep_was_correct else 'INCORRECT'}")

        self._reset_current_rep_tracking()
        if self.is_squat:
            self._squat_start_valid = start_valid
        if self.is_standard_pushup:
            self._pushup_start_valid = start_valid
            self._pushup_initial_start_confirmed = True
        return (True, rep_was_correct)

    def _reset_current_rep_tracking(self) -> None:
        """Remet a zero le suivi de la repetition en cours."""
        self.phase_sequence.clear()
        self.current_rep_frame_count = 0
        self.current_rep_error_count = 0
        self.current_rep_key_phase_frames = 0
        self.has_reached_bottom = False
        self.has_reached_key_phase = False
        self.is_in_starting_position = True
        self.rep_started = False
        self._squat_start_ready_frames = 0
        self._squat_final_ready_frames = 0
        self._squat_start_invalid_frames = 0
        self._pushup_start_ready_frames = 0
        self._pushup_final_ready_frames = 0
        self._pushup_start_invalid_frames = 0

    def get_required_metrics(self) -> List[str]:
        """Retourne les metriques necessaires au verrou de depart du compteur."""
        if self.is_standard_pushup:
            return [
                'full_body_visible',
                'visible_joints_ratio',
                'confident_visible_joints_ratio',
                'visibility_confidence_min',
                'visibility_confidence_avg',
                'elbow_angle_left',
                'elbow_angle_right',
                'hip_angle',
                'spine_angle',
                'camera_view',
                'body_horizontal_ratio',
                'hand_distance',
                'shoulder_wrist_alignment_left',
                'shoulder_wrist_alignment_right',
            ]

        if not self.is_squat:
            return []

        return [
            'full_body_visible',
            'knee_angle_avg',
            'knee_angle_left',
            'knee_angle_right',
            'hip_angle',
            'spine_angle',
            'shoulder_hip_vertical_ratio',
            'stance_width_ratio',
        ]

    def _phase_value(
        self,
        phase_config: Dict,
        name: str,
        default: float,
        use_subsequent_thresholds: bool = False,
    ) -> float:
        if use_subsequent_thresholds:
            subseq_name = name.replace('pushup_start_', 'pushup_subseq_start_')
            return float(phase_config.get(subseq_name, phase_config.get(name, default)))
        return float(phase_config.get(name, default))

    def _is_standard_pushup_start_position_valid(
        self,
        metrics: Optional[Dict[str, float]],
        require_stability: bool = True,
        use_subsequent_thresholds: bool = False,
    ) -> bool:
        """Valide la planche haute avant d'autoriser le comptage des pompes."""
        if not metrics:
            self._prev_pushup_start_metrics = None
            return False

        phase_config = self.exercise_config.get('phase_config', {})
        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        visible_ratio = float(metrics.get('visible_joints_ratio', 0.0))
        confident_ratio = float(metrics.get('confident_visible_joints_ratio', 0.0))
        confidence_min = float(metrics.get('visibility_confidence_min', 0.0))
        confidence_avg = float(metrics.get('visibility_confidence_avg', 0.0))
        elbow_left = float(metrics.get('elbow_angle_left', 0.0))
        elbow_right = float(metrics.get('elbow_angle_right', 0.0))
        elbow_avg = (elbow_left + elbow_right) / 2.0
        hip_angle = float(metrics.get('hip_angle', 0.0))
        spine_angle = float(metrics.get('spine_angle', 0.0))
        horizontal_ratio = float(metrics.get('body_horizontal_ratio', 0.0))
        camera_view = str(metrics.get('camera_view', 'side')).strip().lower()
        hand_distance = float(metrics.get('hand_distance', 0.0))
        shoulder_wrist_left = float(metrics.get('shoulder_wrist_alignment_left', 0.0))
        shoulder_wrist_right = float(metrics.get('shoulder_wrist_alignment_right', 0.0))
        confidence_min_threshold = self._phase_value(
            phase_config,
            'pushup_start_visibility_confidence_min',
            0.0,
            use_subsequent_thresholds,
        )
        horizontal_threshold = self._phase_value(
            phase_config,
            'pushup_start_body_horizontal_ratio_min',
            0.65,
            use_subsequent_thresholds,
        )
        allow_front_view_fallback = bool(
            phase_config.get('pushup_allow_front_view_horizontal_fallback', True)
        )
        body_orientation_ok = (
            horizontal_ratio >= horizontal_threshold
            or (allow_front_view_fallback and camera_view == 'front')
        )

        posture_ok = (
            full_body_visible
            >= self._phase_value(
                phase_config,
                'pushup_start_full_body_visible_min',
                1.0,
                use_subsequent_thresholds,
            )
            and visible_ratio
            >= self._phase_value(
                phase_config,
                'pushup_start_visible_joints_ratio_min',
                1.0,
                use_subsequent_thresholds,
            )
            and confident_ratio
            >= self._phase_value(
                phase_config,
                'pushup_start_confident_visible_joints_ratio_min',
                0.69,
                use_subsequent_thresholds,
            )
            and confidence_min >= confidence_min_threshold
            and confidence_avg
            >= self._phase_value(
                phase_config,
                'pushup_start_visibility_confidence_avg_min',
                0.60,
                use_subsequent_thresholds,
            )
            and elbow_avg
            >= self._phase_value(
                phase_config,
                'pushup_start_elbow_min',
                150.0,
                use_subsequent_thresholds,
            )
            and spine_angle
            >= self._phase_value(
                phase_config,
                'pushup_start_spine_min',
                150.0,
                use_subsequent_thresholds,
            )
            and self._phase_value(
                phase_config,
                'pushup_start_hip_min',
                145.0,
                use_subsequent_thresholds,
            )
            <= hip_angle
            <= self._phase_value(
                phase_config,
                'pushup_start_hip_max',
                185.0,
                use_subsequent_thresholds,
            )
            and body_orientation_ok
            and self._phase_value(
                phase_config,
                'pushup_start_hand_distance_min',
                0.90,
                use_subsequent_thresholds,
            )
            <= hand_distance
            <= self._phase_value(
                phase_config,
                'pushup_start_hand_distance_max',
                2.50,
                use_subsequent_thresholds,
            )
            and self._phase_value(
                phase_config,
                'pushup_start_shoulder_wrist_align_min',
                0.0,
                use_subsequent_thresholds,
            )
            <= min(shoulder_wrist_left, shoulder_wrist_right)
            and max(shoulder_wrist_left, shoulder_wrist_right)
            <= self._phase_value(
                phase_config,
                'pushup_start_shoulder_wrist_align_max',
                100.0,
                use_subsequent_thresholds,
            )
        )

        stable_ok = True
        if require_stability and self._prev_pushup_start_metrics is not None:
            prev = self._prev_pushup_start_metrics
            stable_ok = (
                abs(elbow_avg - prev['elbow_avg'])
                <= float(phase_config.get('pushup_start_stability_elbow_delta_max', 4.5))
                and abs(spine_angle - prev['spine_angle'])
                <= float(phase_config.get('pushup_start_stability_spine_delta_max', 4.5))
                and abs(hip_angle - prev['hip_angle'])
                <= float(phase_config.get('pushup_start_stability_hip_delta_max', 4.5))
                and abs(horizontal_ratio - prev['horizontal_ratio'])
                <= float(
                    phase_config.get(
                        'pushup_start_stability_horizontal_delta_max',
                        phase_config.get('pushup_start_stability_incline_delta_max', 0.08),
                    )
                )
                and abs(hand_distance - prev['hand_distance'])
                <= float(phase_config.get('pushup_start_stability_hand_distance_delta_max', 0.08))
            )

        self._prev_pushup_start_metrics = {
            'elbow_avg': elbow_avg,
            'spine_angle': spine_angle,
            'hip_angle': hip_angle,
            'horizontal_ratio': horizontal_ratio,
            'hand_distance': hand_distance,
        }
        return posture_ok and stable_ok

    def _is_standard_pushup_bottom_position_valid(
        self,
        metrics: Optional[Dict[str, float]],
    ) -> bool:
        if not metrics:
            return False

        phase_config = self.exercise_config.get('phase_config', {})
        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        visible_ratio = float(metrics.get('visible_joints_ratio', 0.0))
        confident_ratio = float(metrics.get('confident_visible_joints_ratio', 0.0))
        elbow_left = float(metrics.get('elbow_angle_left', 180.0))
        elbow_right = float(metrics.get('elbow_angle_right', 180.0))
        elbow_avg = (elbow_left + elbow_right) / 2.0
        prefix = (
            'pushup_subseq_count_bottom_'
            if self._pushup_initial_start_confirmed
            else 'pushup_count_bottom_'
        )
        return (
            elbow_avg <= float(phase_config.get('pushup_count_bottom_elbow_max', 107.0))
            and full_body_visible
            >= float(
                phase_config.get(
                    f'{prefix}full_body_visible_min',
                    phase_config.get('pushup_count_bottom_full_body_visible_min', 1.0),
                )
            )
            and visible_ratio
            >= float(
                phase_config.get(
                    f'{prefix}visible_joints_ratio_min',
                    phase_config.get('pushup_count_bottom_visible_joints_ratio_min', 1.0),
                )
            )
            and confident_ratio
            >= float(
                phase_config.get(
                    f'{prefix}confident_visible_joints_ratio_min',
                    phase_config.get('pushup_count_bottom_confident_visible_joints_ratio_min', 0.69),
                )
            )
        )

    def _can_start_rep_in_motion(self, metrics: Optional[Dict[str, float]]) -> bool:
        if not self.squat_allow_in_motion_start:
            return False
        if self.rep_count > 0:
            return False
        return self._is_squat_in_motion_start_valid(metrics)

    def _is_squat_start_position_valid(
        self,
        metrics: Optional[Dict[str, float]],
        require_stability: bool = True,
    ) -> bool:
        """
        Valide la position initiale du Squat avant le debut d'une repetition.
        """
        if not metrics:
            self._prev_start_metrics = None
            return False

        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        knee_angle_left = float(metrics.get('knee_angle_left', 0.0))
        knee_angle_right = float(metrics.get('knee_angle_right', 0.0))
        knee_angle_avg = metrics.get('knee_angle_avg')
        if knee_angle_avg is None:
            knee_angle_avg = (knee_angle_left + knee_angle_right) / 2.0
        knee_angle_avg = float(knee_angle_avg)

        knee_angle = (
            max(knee_angle_left, knee_angle_right, knee_angle_avg)
            if self.is_side_view
            else knee_angle_avg
        )
        hip_angle = float(metrics.get('hip_angle', 0.0))
        spine_angle = float(metrics.get('spine_angle', 0.0))
        torso_ratio = float(metrics.get('shoulder_hip_vertical_ratio', 0.0))
        stance_ratio = float(metrics.get('stance_width_ratio', 0.0))

        posture_ok = (
            full_body_visible >= self.squat_start_visibility_min
            and knee_angle >= self.squat_start_knee_min
            and knee_angle <= self.squat_start_knee_max
            and hip_angle >= self.squat_start_hip_min
            and spine_angle >= self.squat_start_spine_min
            and self.squat_start_torso_ratio_min <= torso_ratio <= self.squat_start_torso_ratio_max
            and self.squat_start_stance_width_ratio_min
            <= stance_ratio
            <= self.squat_start_stance_width_ratio_max
        )

        stable_ok = True
        if require_stability and self._prev_start_metrics is not None:
            prev = self._prev_start_metrics
            stance_stable_ok = (
                True
                if not self.squat_enforce_stance_width
                else abs(stance_ratio - prev['stance_ratio'])
                <= self.squat_start_stability_stance_ratio_delta_max
            )
            stable_ok = (
                abs(knee_angle - prev['knee_angle']) <= self.squat_start_stability_knee_delta_max
                and abs(hip_angle - prev['hip_angle']) <= self.squat_start_stability_hip_delta_max
                and abs(spine_angle - prev['spine_angle']) <= self.squat_start_stability_spine_delta_max
                and abs(torso_ratio - prev['torso_ratio'])
                <= self.squat_start_stability_torso_ratio_delta_max
                and stance_stable_ok
            )

        self._prev_start_metrics = {
            'knee_angle': knee_angle,
            'hip_angle': hip_angle,
            'spine_angle': spine_angle,
            'torso_ratio': torso_ratio,
            'stance_ratio': stance_ratio,
        }
        return posture_ok and stable_ok

    def _is_squat_in_motion_start_valid(self, metrics: Optional[Dict[str, float]]) -> bool:
        """Option de secours desactivee par defaut pour commencer en mouvement."""
        if not metrics:
            return False

        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        knee_angle = float(metrics.get('knee_angle_avg', 180.0))
        hip_angle = float(metrics.get('hip_angle', 180.0))
        return (
            full_body_visible >= self.squat_in_motion_visibility_min
            and knee_angle <= (self.squat_start_knee_min - 5.0)
            and hip_angle <= (self.squat_start_hip_min + 5.0)
        )
    
    def _is_rep_completed(self) -> bool:
        """
        Verifie si une repetition complete a ete effectuee.
        
        Logique:
        - Depart: position de départ (self.start_phase, ex: 'stand' ou 'pike_start')
        - Descente: passer par la phase clé (self.key_phase, ex: 'bottom' ou 'bottom_scoop')
        - Retour: revenir à la position de départ
        
        Returns:
            True si une repetition est complete
        """
        current = self.current_phase
        previous = self.last_phase
        
        # Detecter le passage en phase clé (bottom, bottom_scoop, etc.)
        if current == self.key_phase:
            self.has_reached_key_phase = True
            self.has_reached_bottom = True  # Pour compatibilité
            self.is_in_starting_position = False
        
        # Detecter le retour à la phase de départ après être passé par la phase clé
        if current == self.start_phase and previous != self.start_phase:
            # On vient d'arriver en position de départ
            if self.has_reached_key_phase and not self.is_in_starting_position:
                # Cycle complet: start_phase -> key_phase -> start_phase
                return True
        
        return False
    
    def get_count(self) -> int:
        """Retourne le nombre total de repetitions."""
        return self.rep_count
    
    def get_correct_count(self) -> int:
        """Retourne le nombre de repetitions CORRECTES."""
        return self.rep_correct
    
    def get_incorrect_count(self) -> int:
        """Retourne le nombre de repetitions INCORRECTES."""
        return self.rep_incorrect
    
    def reset(self):
        """Reinitialise le compteur."""
        self.rep_count = 0
        self.rep_correct = 0
        self.rep_incorrect = 0
        self.current_phase = None
        self.last_phase = None
        self.phase_sequence.clear()
        self.current_rep_frame_count = 0
        self.current_rep_error_count = 0
        self.current_rep_key_phase_frames = 0
        self.has_reached_bottom = False
        self.has_reached_key_phase = False
        self.is_in_starting_position = True
        self.rep_started = False
        self._prev_start_metrics = None
        self._squat_start_valid = False
        self._squat_start_ready_frames = 0
        self._squat_final_ready_frames = 0
        self._squat_start_invalid_frames = 0
    
    def get_stats(self) -> Dict:
        """
        Retourne les statistiques du compteur.
        
        Returns:
            Dictionnaire avec statistiques
        """
        return {
            'rep_count': self.rep_count,
            'rep_correct': self.rep_correct,
            'rep_incorrect': self.rep_incorrect,
            'current_phase': self.current_phase,
            'phase_sequence': self.phase_sequence[-10:]  # Dernieres 10 phases
        }
