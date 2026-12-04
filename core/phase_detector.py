"""
Phase Detector - Detecteur de phase d'exercice.
Responsabilite: Determiner la phase actuelle de l'exercice basee sur la metrique principale.
Logique pure, configurable via parametres.
"""

from typing import Dict, Optional, List
from enum import Enum


class Phase(Enum):
    """Phases generiques pour tous les exercices."""
    UNKNOWN = "unknown"
    STAND = "stand"
    DOWN = "down"
    BOTTOM = "bottom"
    UP = "up"
    PLANK = "plank"  # Pour pompes
    HOLD = "hold"  # Pour exercices isometriques


class PhaseDetector:
    """
    Detecteur de phase d'exercice generique.
    Utilise la metrique principale (primary_joint) et les seuils configurables.
    """
    
    def __init__(self, exercise_config: Dict, rules: List[Dict] = None):
        """
        Initialise le detecteur de phase.
        
        Args:
            exercise_config: Configuration de l'exercice depuis MongoDB
                - primary_joint: Articulation principale (ex: 'knee', 'elbow')
                - phase_config: Configuration des seuils
                - phases: Liste des phases possibles
            rules: Liste des règles (pour extraire les phases spécifiques)
        """
        self.exercise_config = exercise_config
        self.exercise_name = exercise_config.get('name', 'Exercise')
        self.primary_joint = exercise_config.get('primary_joint', 'knee')
        
        # Configuration des phases
        phase_config = exercise_config.get('phase_config', {})
        self.stand_threshold = phase_config.get('stand_threshold', 160)
        self.bottom_threshold = phase_config.get('bottom_threshold', 90)
        self.hysteresis_buffer = phase_config.get('hysteresis_buffer', 5)
        
        # Seuils spécifiques pour les exercices avancés (Hindu Push-Up)
        self.pike_threshold = phase_config.get('pike_threshold', 120)
        self.cobra_threshold = phase_config.get('cobra_threshold', 170)
        
        # Extraire les phases uniques depuis les règles
        self.custom_phases = self._extract_phases_from_rules(rules)
        self.use_custom_phases = len(self.custom_phases) > 0 and not self._has_generic_phases()
        
        # Etat interne
        if self.use_custom_phases:
            self.current_phase = self.custom_phases[0] if self.custom_phases else 'unknown'
        else:
            self.current_phase = Phase.STAND
        self.previous_angle = None
        self.previous_hip_angle = None
        self.frames_in_current_phase = 0
        self.has_reached_key_phase_in_cycle = False
        
        # Phases disponibles depuis la config MongoDB
        self.available_phases = [p.get('name') for p in exercise_config.get('phases', [])]
        
        print(f"[PhaseDetector] Initialise pour: {self.exercise_name}")
        print(f"  Primary joint: {self.primary_joint}")
        print(f"  Thresholds: stand={self.stand_threshold}°, bottom={self.bottom_threshold}°")
        if self.use_custom_phases:
            print(f"  Phases personnalisées: {self.custom_phases}")
        else:
            print(f"  Phases génériques: stand, down, bottom, up")
    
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

    # Sequence des phases du squat
    _SQUAT_PHASE_SEQUENCE = ('stand', 'down', 'bottom', 'up')
    _PUSHUP_PHASE_SEQUENCE = ('stand', 'down', 'bottom', 'up')

    def _is_squat_exercise(self) -> bool:
        """Verifie si l'exercice courant doit utiliser la logique Squat."""
        return self.exercise_name.strip().lower() == 'squat'

    def _is_standard_pushup_exercise(self) -> bool:
        """Verifie si l'exercice courant doit utiliser le verrou Standard Push-Up."""
        normalized_name = self.exercise_name.strip().lower().replace('_', ' ')
        return normalized_name in {'standard push-up', 'standard push up'}
    
    def detect_phase(self, metrics: Dict[str, float]) -> str:
        """
        Detecte la phase actuelle basee sur les metriques.
        
        Args:
            metrics: Dictionnaire des metriques calculees
        
        Returns:
            Nom de la phase actuelle (string)
        """
        if self._is_squat_exercise():
            return self._detect_squat_phases(metrics)

        if self._is_standard_pushup_exercise():
            return self._detect_standard_pushup_phases(metrics)

        if self.use_custom_phases:
            # Utiliser la détection personnalisée
            return self._detect_custom_phase(metrics)
        else:
            # Utiliser la détection générique classique
            return self._detect_generic_phase(metrics)
    
    def _detect_generic_phase(self, metrics: Dict[str, float]) -> str:
        """
        Détection générique des phases (stand, down, bottom, up).
        
        Args:
            metrics: Dictionnaire des métriques calculées
        
        Returns:
            Nom de la phase actuelle
        """
        # Determiner la metrique a utiliser
        metric_key = self._get_primary_metric_key(metrics)
        
        if metric_key not in metrics:
            return self.current_phase.value if isinstance(self.current_phase, Phase) else self.current_phase
        
        angle = metrics[metric_key]
        
        # Machine a etats pour la detection de phase
        if self.current_phase == Phase.STAND:
            if angle < self.stand_threshold - self.hysteresis_buffer:
                self.current_phase = Phase.DOWN
        
        elif self.current_phase == Phase.DOWN:
            if angle <= self.bottom_threshold + self.hysteresis_buffer:
                self.current_phase = Phase.BOTTOM
            elif angle > self.stand_threshold - self.hysteresis_buffer:
                self.current_phase = Phase.STAND
        
        elif self.current_phase == Phase.BOTTOM:
            if angle > self.bottom_threshold + self.hysteresis_buffer:
                self.current_phase = Phase.UP
        
        elif self.current_phase == Phase.UP:
            if angle >= self.stand_threshold - self.hysteresis_buffer:
                self.current_phase = Phase.STAND
        
        self.previous_angle = angle
        return self.current_phase.value

    @property
    def is_squat_armed_in_motion(self) -> bool:
        """Expose si le cycle Squat a ete arme pendant un mouvement."""
        return getattr(self, '_squat_armed_in_motion', False)

    def _detect_squat_phases(self, metrics: Dict[str, float]) -> str:
        """
        Detection specifique du Squat.
        Le cycle ne peut quitter 'stand' qu'apres validation d'une vraie posture initiale.
        """
        phase_config = self.exercise_config.get('phase_config', {})
        camera_orientation = str(self.exercise_config.get('camera_orientation', '')).strip().lower()
        is_side_view = camera_orientation == 'side'

        min_phase_frames = int(phase_config.get('min_phase_frames', 4))
        stand_hip_min = float(phase_config.get('stand_hip_min', 145))
        stand_spine_min = float(phase_config.get('stand_spine_min', 150))
        bottom_hip_max = float(phase_config.get('bottom_hip_max', 130))
        stand_visibility_min = float(phase_config.get('stand_visibility_min', 1.0))
        ready_frames_required = max(3, int(phase_config.get('ready_frames_required', 5)))

        enforce_stance_width = bool(
            phase_config.get('squat_enforce_stance_width', not is_side_view)
        )
        stand_stance_width_ratio_min = float(
            phase_config.get('squat_start_stance_width_ratio_min', 0.70)
        )
        stand_stance_width_ratio_max = float(
            phase_config.get('squat_start_stance_width_ratio_max', 1.60)
        )
        if not enforce_stance_width:
            stand_stance_width_ratio_min = 0.0
            stand_stance_width_ratio_max = 10.0

        allow_in_motion_arming = bool(phase_config.get('allow_in_motion_arming', False))
        allow_startup_in_motion_fallback = bool(
            phase_config.get('squat_allow_startup_in_motion_fallback', False)
        )
        startup_in_motion_fallback_frames = int(
            phase_config.get('startup_in_motion_fallback_frames', 45)
        )
        in_motion_arm_frames_required = int(phase_config.get('in_motion_arm_frames_required', 2))
        in_motion_knee_margin = float(phase_config.get('in_motion_knee_margin', 12.0))
        in_motion_visibility_min = float(
            phase_config.get('squat_in_motion_visibility_min', stand_visibility_min)
        )
        in_motion_hip_max = float(phase_config.get('in_motion_hip_max', stand_hip_min))

        knee_avg = metrics.get('knee_angle_avg')
        knee_left = metrics.get('knee_angle_left')
        knee_right = metrics.get('knee_angle_right')
        if knee_avg is None and knee_left is None and knee_right is None:
            return self.get_current_phase()
        if knee_left is None:
            knee_left = knee_avg
        if knee_right is None:
            knee_right = knee_avg
        if knee_avg is None:
            knee_avg = (float(knee_left) + float(knee_right)) / 2.0

        knee_left = float(knee_left if knee_left is not None else 0.0)
        knee_right = float(knee_right if knee_right is not None else 0.0)
        knee_avg = float(knee_avg)

        if is_side_view:
            knee_for_stand = max(knee_left, knee_right, knee_avg)
            knee_for_bottom = min(knee_left, knee_right, knee_avg)
            knee_signal = knee_for_bottom
        else:
            knee_for_stand = knee_avg
            knee_for_bottom = knee_avg
            knee_signal = knee_avg

        detected_camera_view = str(metrics.get('camera_view', '')).strip().lower()
        hip = float(metrics.get('hip_angle', 180.0))
        spine = float(metrics.get('spine_angle', 180.0))
        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        stance_width_ratio = float(metrics.get('stance_width_ratio', 0.0))

        stand_enter = float(self.stand_threshold) - float(self.hysteresis_buffer)
        bottom_enter = float(self.bottom_threshold) + float(self.hysteresis_buffer)

        use_hip_for_bottom = detected_camera_view != 'front'

        in_stand_posture = (
            knee_for_stand >= stand_enter
            and hip >= stand_hip_min
            and spine >= stand_spine_min
        )
        in_bottom_posture = knee_for_bottom <= bottom_enter and (
            not use_hip_for_bottom or hip <= bottom_hip_max
        )
        stance_ok = (
            stand_stance_width_ratio_min
            <= stance_width_ratio
            <= stand_stance_width_ratio_max
        )
        ready_pose = in_stand_posture and full_body_visible >= stand_visibility_min and stance_ok

        if not hasattr(self, '_squat_ready_frames'):
            self._squat_ready_frames = 0
        if not hasattr(self, '_squat_cycle_armed'):
            self._squat_cycle_armed = False
        if not hasattr(self, '_squat_armed_in_motion'):
            self._squat_armed_in_motion = False
        if not hasattr(self, '_squat_in_motion_frames'):
            self._squat_in_motion_frames = 0

        if ready_pose:
            self._squat_ready_frames += 1
        else:
            self._squat_ready_frames = 0

        is_ready = self._squat_ready_frames >= ready_frames_required
        current = self.get_current_phase()
        if current not in {'stand', 'down', 'bottom', 'up'}:
            current = 'stand'
        self.current_phase = current

        if current == 'stand':
            if is_ready:
                self._squat_cycle_armed = True
                self._squat_armed_in_motion = False
                self._squat_in_motion_frames = 0

            if not self._squat_cycle_armed:
                allow_in_motion_for_startup = (
                    allow_startup_in_motion_fallback
                    and self.frames_in_current_phase <= startup_in_motion_fallback_frames
                )
                if allow_in_motion_arming or allow_in_motion_for_startup:
                    in_motion_candidate = (
                        full_body_visible >= in_motion_visibility_min
                        and knee_for_bottom <= (stand_enter - in_motion_knee_margin)
                        and hip <= in_motion_hip_max
                        and self.previous_angle is not None
                        and knee_signal < self.previous_angle
                    )
                    if in_motion_candidate:
                        self._squat_in_motion_frames += 1
                    else:
                        self._squat_in_motion_frames = 0

                    if self._squat_in_motion_frames >= in_motion_arm_frames_required:
                        self._squat_cycle_armed = True
                        self._squat_armed_in_motion = True

                if not self._squat_cycle_armed:
                    self.previous_angle = knee_signal
                    self.frames_in_current_phase += 1
                    return 'stand'

            self._squat_in_motion_frames = 0

            if in_bottom_posture and self.frames_in_current_phase >= min_phase_frames:
                self.current_phase = 'bottom'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = True
                self._squat_cycle_armed = False
            elif (
                self.previous_angle is not None
                and knee_signal < self.previous_angle
                and knee_for_bottom < stand_enter
            ):
                self.current_phase = 'down'
                self.frames_in_current_phase = 0
                self._squat_cycle_armed = False

        elif current == 'down':
            if in_bottom_posture and self.frames_in_current_phase >= min_phase_frames:
                self.current_phase = 'bottom'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = True
            elif self.previous_angle is not None and knee_signal > self.previous_angle:
                self.current_phase = 'up'
                self.frames_in_current_phase = 0

        elif current == 'bottom':
            if (
                self.previous_angle is not None
                and knee_signal > self.previous_angle
                and self.frames_in_current_phase >= min_phase_frames
            ):
                self.current_phase = 'up'
                self.frames_in_current_phase = 0

        elif current == 'up':
            if is_ready and self.frames_in_current_phase >= min_phase_frames:
                self.current_phase = 'stand'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = False
                self._squat_armed_in_motion = False
            elif (
                self.previous_angle is not None
                and knee_signal < self.previous_angle
                and knee_for_bottom < stand_enter
            ):
                self.current_phase = 'down'
                self.frames_in_current_phase = 0

        # Fallback: si la phase est inconnue / hors sequence, reinitialiser
        if self.current_phase not in self._SQUAT_PHASE_SEQUENCE:
            if is_ready:
                self.current_phase = 'stand'
                self.has_reached_key_phase_in_cycle = False
                self._squat_armed_in_motion = False
            elif in_bottom_posture:
                self.current_phase = 'bottom'
                self.has_reached_key_phase_in_cycle = True
            else:
                self.current_phase = 'down'

        self.frames_in_current_phase += 1
        self.previous_angle = knee_signal
        return self.get_current_phase()

    def _detect_standard_pushup_phases(self, metrics: Dict[str, float]) -> str:
        """
        Detection specifique Standard Push-Up.

        Le cycle reste bloque sur 'stand' tant que la posture initiale n'a pas
        ete validee: corps visible, horizontal au sol, bras tendus et stable.
        """
        phase_config = self.exercise_config.get('phase_config', {})

        min_phase_frames = int(phase_config.get('min_phase_frames', 3))
        ready_frames_required = max(
            1,
            int(
                phase_config.get(
                    'pushup_start_ready_frames_required',
                    phase_config.get('ready_frames_required', 5),
                )
            ),
        )
        not_ready_frames_to_reset = max(
            1,
            int(phase_config.get('pushup_start_not_ready_frames_to_reset', 12)),
        )
        min_bottom_frames = max(1, int(phase_config.get('pushup_min_bottom_frames', 2)))

        elbow_left = metrics.get('elbow_angle_left')
        elbow_right = metrics.get('elbow_angle_right')
        if elbow_left is None and elbow_right is None:
            return self.get_current_phase()
        if elbow_left is None:
            elbow_left = elbow_right
        if elbow_right is None:
            elbow_right = elbow_left

        elbow_left = float(elbow_left if elbow_left is not None else 180.0)
        elbow_right = float(elbow_right if elbow_right is not None else 180.0)
        elbow_avg = (elbow_left + elbow_right) / 2.0

        stand_enter = float(self.stand_threshold) - float(self.hysteresis_buffer)
        bottom_enter = min(
            float(self.bottom_threshold) + float(self.hysteresis_buffer),
            float(phase_config.get('pushup_count_bottom_elbow_max', 107.0)),
        )

        current = self.get_current_phase()
        if current not in set(self._PUSHUP_PHASE_SEQUENCE):
            current = 'stand'
        self.current_phase = current

        use_subsequent_thresholds = current != 'stand' or self.has_reached_key_phase_in_cycle
        start_ready = self._is_pushup_start_pose_ready(
            metrics,
            phase_config,
            use_subsequent_thresholds=use_subsequent_thresholds,
        )
        in_bottom_posture = (
            elbow_avg <= bottom_enter
            and self._is_pushup_bottom_pose_ready(
                metrics,
                phase_config,
                use_subsequent_thresholds=use_subsequent_thresholds,
            )
        )

        if not hasattr(self, '_pushup_ready_frames'):
            self._pushup_ready_frames = 0
        if not hasattr(self, '_pushup_not_ready_frames'):
            self._pushup_not_ready_frames = 0
        if not hasattr(self, '_pushup_cycle_armed'):
            self._pushup_cycle_armed = False
        if not hasattr(self, '_pushup_bottom_frames'):
            self._pushup_bottom_frames = 0

        if start_ready:
            self._pushup_ready_frames += 1
            self._pushup_not_ready_frames = 0
        else:
            self._pushup_ready_frames = 0
            self._pushup_not_ready_frames += 1
            if self._pushup_not_ready_frames >= not_ready_frames_to_reset:
                self._pushup_cycle_armed = False

        is_ready = self._pushup_ready_frames >= ready_frames_required

        if current == 'stand':
            if is_ready:
                self._pushup_cycle_armed = True

            if not self._pushup_cycle_armed:
                self.previous_angle = elbow_avg
                self.frames_in_current_phase += 1
                return 'stand'

            if in_bottom_posture and self.frames_in_current_phase >= min_phase_frames:
                self.current_phase = 'bottom'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = True
                self._pushup_bottom_frames = 1
            elif (
                self.previous_angle is not None
                and elbow_avg < self.previous_angle
                and elbow_avg < stand_enter
            ):
                self.current_phase = 'down'
                self.frames_in_current_phase = 0

        elif current == 'down':
            if in_bottom_posture:
                self._pushup_bottom_frames += 1
            else:
                self._pushup_bottom_frames = 0

            if self._pushup_bottom_frames >= min_bottom_frames:
                self.current_phase = 'bottom'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = True
            elif self.previous_angle is not None and elbow_avg > self.previous_angle:
                self.current_phase = 'up'
                self.frames_in_current_phase = 0

        elif current == 'bottom':
            if in_bottom_posture:
                self._pushup_bottom_frames += 1
            if (
                self.previous_angle is not None
                and elbow_avg > self.previous_angle
                and self.frames_in_current_phase >= min_phase_frames
            ):
                self.current_phase = 'up'
                self.frames_in_current_phase = 0

        elif current == 'up':
            if start_ready and elbow_avg >= stand_enter and self.frames_in_current_phase >= min_phase_frames:
                self.current_phase = 'stand'
                self.frames_in_current_phase = 0
                self.has_reached_key_phase_in_cycle = False
                self._pushup_cycle_armed = True
                self._pushup_bottom_frames = 0
            elif (
                self.previous_angle is not None
                and elbow_avg < self.previous_angle
                and elbow_avg < stand_enter
            ):
                self.current_phase = 'down'
                self.frames_in_current_phase = 0

        self.frames_in_current_phase += 1
        self.previous_angle = elbow_avg
        return self.get_current_phase()

    def _pushup_phase_value(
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

    def _is_pushup_start_pose_ready(
        self,
        metrics: Dict[str, float],
        phase_config: Dict,
        use_subsequent_thresholds: bool = False,
    ) -> bool:
        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        visible_ratio = float(metrics.get('visible_joints_ratio', 0.0))
        confident_ratio = float(metrics.get('confident_visible_joints_ratio', 0.0))
        confidence_min = float(metrics.get('visibility_confidence_min', 0.0))
        confidence_avg = float(metrics.get('visibility_confidence_avg', 0.0))
        elbow_left = float(metrics.get('elbow_angle_left', 0.0))
        elbow_right = float(metrics.get('elbow_angle_right', 0.0))
        elbow_avg = (elbow_left + elbow_right) / 2.0
        spine = float(metrics.get('spine_angle', 0.0))
        hip = float(metrics.get('hip_angle', 0.0))
        body_horizontal_ratio = float(metrics.get('body_horizontal_ratio', 0.0))
        camera_view = str(metrics.get('camera_view', 'side')).strip().lower()
        hand_distance = float(metrics.get('hand_distance', 0.0))
        shoulder_wrist_left = float(metrics.get('shoulder_wrist_alignment_left', 0.0))
        shoulder_wrist_right = float(metrics.get('shoulder_wrist_alignment_right', 0.0))
        confidence_min_threshold = self._pushup_phase_value(
            phase_config,
            'pushup_start_visibility_confidence_min',
            0.0,
            use_subsequent_thresholds,
        )
        horizontal_threshold = self._pushup_phase_value(
            phase_config,
            'pushup_start_body_horizontal_ratio_min',
            0.65,
            use_subsequent_thresholds,
        )
        allow_front_view_fallback = bool(
            phase_config.get('pushup_allow_front_view_horizontal_fallback', True)
        )
        body_orientation_ok = (
            body_horizontal_ratio >= horizontal_threshold
            or (allow_front_view_fallback and camera_view == 'front')
        )

        return (
            full_body_visible >= self._pushup_phase_value(
                phase_config,
                'pushup_start_full_body_visible_min',
                1.0,
                use_subsequent_thresholds,
            )
            and visible_ratio >= self._pushup_phase_value(
                phase_config,
                'pushup_start_visible_joints_ratio_min',
                1.0,
                use_subsequent_thresholds,
            )
            and confident_ratio >= self._pushup_phase_value(
                phase_config,
                'pushup_start_confident_visible_joints_ratio_min',
                0.69,
                use_subsequent_thresholds,
            )
            and confidence_min >= confidence_min_threshold
            and confidence_avg >= self._pushup_phase_value(
                phase_config,
                'pushup_start_visibility_confidence_avg_min',
                0.60,
                use_subsequent_thresholds,
            )
            and elbow_avg >= self._pushup_phase_value(
                phase_config,
                'pushup_start_elbow_min',
                150.0,
                use_subsequent_thresholds,
            )
            and spine >= self._pushup_phase_value(
                phase_config,
                'pushup_start_spine_min',
                150.0,
                use_subsequent_thresholds,
            )
            and self._pushup_phase_value(
                phase_config,
                'pushup_start_hip_min',
                145.0,
                use_subsequent_thresholds,
            )
            <= hip
            <= self._pushup_phase_value(
                phase_config,
                'pushup_start_hip_max',
                185.0,
                use_subsequent_thresholds,
            )
            and body_orientation_ok
            and self._pushup_phase_value(
                phase_config,
                'pushup_start_hand_distance_min',
                0.90,
                use_subsequent_thresholds,
            )
            <= hand_distance
            <= self._pushup_phase_value(
                phase_config,
                'pushup_start_hand_distance_max',
                2.50,
                use_subsequent_thresholds,
            )
            and self._pushup_phase_value(
                phase_config,
                'pushup_start_shoulder_wrist_align_min',
                0.0,
                use_subsequent_thresholds,
            )
            <= min(shoulder_wrist_left, shoulder_wrist_right)
            and max(shoulder_wrist_left, shoulder_wrist_right)
            <= self._pushup_phase_value(
                phase_config,
                'pushup_start_shoulder_wrist_align_max',
                100.0,
                use_subsequent_thresholds,
            )
        )

    def _is_pushup_bottom_pose_ready(
        self,
        metrics: Dict[str, float],
        phase_config: Dict,
        use_subsequent_thresholds: bool = False,
    ) -> bool:
        full_body_visible = float(metrics.get('full_body_visible', 0.0))
        visible_ratio = float(metrics.get('visible_joints_ratio', 0.0))
        confident_ratio = float(metrics.get('confident_visible_joints_ratio', 0.0))
        prefix = 'pushup_subseq_count_bottom_' if use_subsequent_thresholds else 'pushup_count_bottom_'
        return (
            full_body_visible >= float(
                phase_config.get(
                    f'{prefix}full_body_visible_min',
                    phase_config.get('pushup_count_bottom_full_body_visible_min', 1.0),
                )
            )
            and visible_ratio >= float(
                phase_config.get(
                    f'{prefix}visible_joints_ratio_min',
                    phase_config.get('pushup_count_bottom_visible_joints_ratio_min', 1.0),
                )
            )
            and confident_ratio >= float(
                phase_config.get(
                    f'{prefix}confident_visible_joints_ratio_min',
                    phase_config.get('pushup_count_bottom_confident_visible_joints_ratio_min', 0.69),
                )
            )
        )
    
    def _detect_custom_phase(self, metrics: Dict[str, float]) -> str:
        """
        Détection personnalisée des phases selon configuration de l'exercice.
        Utilisé pour Hindu Push-Up et autres exercices avec séquence spécifique.
        
        Args:
            metrics: Dictionnaire des métriques calculées
        
        Returns:
            Nom de la phase actuelle
        """
        # Pour Hindu Push-Up: utiliser hip_angle et elbow_angle
        if 'Hindu' in self.exercise_name:
            return self._detect_hindu_phases(metrics)
        
        # Fallback sur détection générique
        return self._detect_generic_phase(metrics)
    
    def _detect_hindu_phases(self, metrics: Dict[str, float]) -> str:
        """
        Détection spécifique pour Hindu Push-Up.
        
        Phases:
        - pike_start: Position V inversé (hanches hautes)
        - glide_forward: Transition (épaules avancent)
        - bottom_scoop: Position basse (coudes pliés)
        - cobra_end: Position cobra (dos cambré)
        
        Args:
            metrics: Dictionnaire des métriques calculées
        
        Returns:
            Nom de la phase actuelle
        """
        hip_angle = metrics.get('hip_angle', 170)
        elbow_angle_left = metrics.get('elbow_angle_left', 170)
        elbow_angle_right = metrics.get('elbow_angle_right', 170)
        elbow_angle_avg = (elbow_angle_left + elbow_angle_right) / 2
        
        # Machine à états pour Hindu Push-Up
        if self.current_phase == 'pike_start' or (self.current_phase not in self.custom_phases and hip_angle <= self.pike_threshold):
            # En position pike (V inversé)
            if hip_angle > self.pike_threshold + 10:  # Commence à descendre
                self.current_phase = 'glide_forward'
        
        elif self.current_phase == 'glide_forward':
            # En transition avant
            if elbow_angle_avg <= self.bottom_threshold + 10:  # Commence à plier les coudes
                self.current_phase = 'bottom_scoop'
            elif hip_angle <= self.pike_threshold:  # Retour en pike
                self.current_phase = 'pike_start'
        
        elif self.current_phase == 'bottom_scoop':
            # En position basse
            if elbow_angle_avg > self.bottom_threshold + 20:  # Commence à remonter
                if hip_angle >= self.cobra_threshold - 10:  # Remontée vers cobra
                    self.current_phase = 'cobra_end'
                else:
                    self.current_phase = 'glide_forward'
        
        elif self.current_phase == 'cobra_end':
            # En position cobra
            if hip_angle < self.cobra_threshold - 20:  # Sort de cobra
                if hip_angle <= self.pike_threshold:
                    self.current_phase = 'pike_start'  # Retour au début
                else:
                    self.current_phase = 'glide_forward'
        
        # Initialisation: détecter la phase de départ
        if self.current_phase not in self.custom_phases:
            if hip_angle <= self.pike_threshold:
                self.current_phase = 'pike_start'
            elif elbow_angle_avg <= self.bottom_threshold + 10:
                self.current_phase = 'bottom_scoop'
            elif hip_angle >= self.cobra_threshold - 10:
                self.current_phase = 'cobra_end'
            else:
                self.current_phase = 'glide_forward'
        
        self.previous_hip_angle = hip_angle
        self.previous_angle = elbow_angle_avg
        
        return self.current_phase
    
    def _get_primary_metric_key(self, metrics: Dict[str, float]) -> str:
        """
        Determine la cle de la metrique principale a utiliser.
        
        Args:
            metrics: Dictionnaire des metriques
        
        Returns:
            Nom de la metrique (ex: 'knee_angle_avg', 'elbow_angle_left')
        """
        # Strategies selon l'articulation principale
        if self.primary_joint == 'knee':
            # Preferer la moyenne si disponible
            if 'knee_angle_avg' in metrics:
                return 'knee_angle_avg'
            elif 'knee_angle_left' in metrics:
                return 'knee_angle_left'
            elif 'knee_angle_right' in metrics:
                return 'knee_angle_right'
        
        elif self.primary_joint == 'elbow':
            # Pour les pompes, utiliser la moyenne des coudes
            if 'elbow_angle_left' in metrics and 'elbow_angle_right' in metrics:
                # Calculer la moyenne a la volee
                avg = (metrics['elbow_angle_left'] + metrics['elbow_angle_right']) / 2
                metrics['elbow_angle_avg'] = avg
                return 'elbow_angle_avg'
            elif 'elbow_angle_left' in metrics:
                return 'elbow_angle_left'
            elif 'elbow_angle_right' in metrics:
                return 'elbow_angle_right'
        
        elif self.primary_joint == 'hip':
            if 'hip_angle' in metrics:
                return 'hip_angle'
            elif 'hip_angle_left' in metrics:
                return 'hip_angle_left'
        
        # Fallback
        return f'{self.primary_joint}_angle'
    
    def get_required_metrics(self) -> List[str]:
        """
        Retourne la liste des métriques potentiellement nécessaires pour la détection de phase.
        Utilisé pour optimiser le calcul des métriques.
        
        Returns:
            Liste des noms de métriques nécessaires
        """
        # Retourner toutes les variantes possibles de la métrique principale
        if self._is_squat_exercise():
            return [
                'knee_angle_avg',
                'knee_angle_left',
                'knee_angle_right',
                'hip_angle',
                'spine_angle',
                'camera_view',
                'full_body_visible',
                'stance_width_ratio',
            ]

        if self._is_standard_pushup_exercise():
            return [
                'elbow_angle_left',
                'elbow_angle_right',
                'hip_angle',
                'spine_angle',
                'full_body_visible',
                'visible_joints_ratio',
                'confident_visible_joints_ratio',
                'visibility_confidence_min',
                'visibility_confidence_avg',
                'camera_view',
                'body_horizontal_ratio',
                'hand_distance',
                'shoulder_wrist_alignment_left',
                'shoulder_wrist_alignment_right',
            ]

        if self.primary_joint == 'knee':
            return ['knee_angle_avg', 'knee_angle_left', 'knee_angle_right']
        elif self.primary_joint == 'elbow':
            return ['elbow_angle_left', 'elbow_angle_right']
        elif self.primary_joint == 'hip':
            return ['hip_angle', 'hip_angle_left', 'hip_angle_right']
        else:
            # Fallback
            return [f'{self.primary_joint}_angle']
    
    def reset(self):
        """Reinitialise le detecteur a l'etat initial."""
        if self.use_custom_phases:
            self.current_phase = self.custom_phases[0] if self.custom_phases else 'unknown'
        else:
            self.current_phase = Phase.STAND
        self.previous_angle = None
        self.previous_hip_angle = None
        self.frames_in_current_phase = 0
        self.has_reached_key_phase_in_cycle = False
        # Reinitialiser les etats squat specifiques
        for attr_name in (
            '_squat_ready_frames',
            '_squat_cycle_armed',
            '_squat_armed_in_motion',
            '_squat_in_motion_frames',
            '_pushup_ready_frames',
            '_pushup_not_ready_frames',
            '_pushup_cycle_armed',
            '_pushup_bottom_frames',
        ):
            if hasattr(self, attr_name):
                delattr(self, attr_name)
    
    def get_current_phase(self) -> str:
        """Retourne la phase actuelle."""
        if isinstance(self.current_phase, Phase):
            return self.current_phase.value
        return self.current_phase
    
    def get_phase_info(self) -> Dict:
        """
        Retourne les informations sur la phase actuelle.
        
        Returns:
            Dictionnaire avec phase et metadonnees
        """
        return {
            'phase': self.get_current_phase(),
            'primary_joint': self.primary_joint,
            'stand_threshold': self.stand_threshold,
            'bottom_threshold': self.bottom_threshold,
            'use_custom_phases': self.use_custom_phases
        }
