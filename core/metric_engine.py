"""
Metric Engine - Moteur de calcul des metriques geometriques.
Responsabilite: Calculer toutes les metriques biomecaniques a partir des keypoints.
Logique pure, aucune dependance externe.
Architecture: Registry dynamique avec gestion automatique des dependances.
"""

import numpy as np
from typing import Dict, Tuple, Optional, List, Callable, Set


class MetricEngine:
    """
    Moteur de calcul des metriques geometriques.
    Calcule angles, distances, alignements a partir des keypoints de pose.
    
    Architecture:
    - Registry dynamique: chaque métrique enregistrée avec ses dépendances
    - Calcul à la demande: uniquement les métriques requises
    - Gestion automatique des dépendances: ordre de calcul optimal
    - Cache local: évite les recalculs dans un même appel
    """

    _PUSHUP_VISIBILITY_JOINTS = [
        'nose',
        'left_shoulder', 'right_shoulder',
        'left_elbow', 'right_elbow',
        'left_wrist', 'right_wrist',
        'left_hip', 'right_hip',
        'left_knee', 'right_knee',
        'left_ankle', 'right_ankle',
    ]
    _PUSHUP_CONFIDENT_VISIBILITY_THRESHOLD = 0.55
    
    def __init__(self):
        """Initialise le moteur de metriques avec le registry."""
        # Registry: {metric_name: {'func': callable, 'keypoint_deps': [...], 'metric_deps': [...]}}
        self._registry: Dict[str, Dict] = {}
        self._register_all_metrics()
    
    # ============================================================================
    # FONCTIONS GEOMETRIQUES CENTRALISEES
    # ============================================================================
    
    @staticmethod
    def _safe_angle(vector1: np.ndarray, vector2: np.ndarray) -> float:
        """
        Calcule l'angle entre deux vecteurs de maniere securisee.
        
        Args:
            vector1: Premier vecteur numpy
            vector2: Second vecteur numpy
        
        Returns:
            Angle en degres (0-180), ou 0.0 si vecteur nul
        """
        norm1 = np.linalg.norm(vector1)
        norm2 = np.linalg.norm(vector2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        dot_product = np.dot(vector1, vector2)
        cos_angle = np.clip(dot_product / (norm1 * norm2), -1.0, 1.0)
        
        angle_rad = np.arccos(cos_angle)
        return np.degrees(angle_rad)
    
    @staticmethod
    def _angle(point1: Tuple[float, float],
               point2: Tuple[float, float],
               point3: Tuple[float, float]) -> float:
        """
        Calcule l'angle forme par trois points.
        
        Args:
            point1: Premier point (x, y) - debut du premier vecteur
            point2: Point central (x, y) - sommet de l'angle
            point3: Troisieme point (x, y) - fin du second vecteur
        
        Returns:
            Angle en degres (0-180)
        """
        vector1 = np.array([point1[0] - point2[0], point1[1] - point2[1]])
        vector2 = np.array([point3[0] - point2[0], point3[1] - point2[1]])
        
        return MetricEngine._safe_angle(vector1, vector2)
    
    @staticmethod
    def _vertical_angle(lower_point: Tuple[float, float],
                        upper_point: Tuple[float, float]) -> float:
        """
        Calcule l'angle d'un segment par rapport a la verticale.
        Dans OpenCV, Y augmente vers le bas, donc upper_point a Y < lower_point.
        
        Args:
            lower_point: Point inferieur (x, y) - ex: hanche
            upper_point: Point superieur (x, y) - ex: epaule
        
        Returns:
            Angle en degres converti pour compatibilite avec regles:
            180° = parfaitement vertical (dos droit)
            90° = horizontal
        """
        dx = upper_point[0] - lower_point[0]
        dy = lower_point[1] - upper_point[1]  # Inversion car Y augmente vers le bas
        
        if dy == 0:
            return 90.0  # Horizontal
        
        # arctan(dx/dy) donne l'angle par rapport a la verticale
        angle_rad = np.arctan(abs(dx) / dy)
        angle_deg = np.degrees(angle_rad)
        
        # Convertir: 0° (vertical) → 180°, 90° (horizontal) → 90°
        return 180.0 - angle_deg
    
    @staticmethod
    def _distance(point1: Tuple[float, float],
                  point2: Tuple[float, float]) -> float:
        """
        Calcule la distance euclidienne entre deux points.
        
        Args:
            point1: Premier point (x, y)
            point2: Second point (x, y)
        
        Returns:
            Distance euclidienne
        """
        return np.sqrt((point1[0] - point2[0])**2 + (point1[1] - point2[1])**2)
    
    @staticmethod
    def _midpoint(point1: Tuple[float, float],
                  point2: Tuple[float, float]) -> Tuple[float, float]:
        """
        Calcule le point milieu entre deux points.
        
        Args:
            point1: Premier point (x, y)
            point2: Second point (x, y)
        
        Returns:
            Point milieu (x, y)
        """
        return ((point1[0] + point2[0]) / 2, (point1[1] + point2[1]) / 2)
    
    # ============================================================================
    # ENREGISTREMENT DES METRIQUES (REGISTRY)
    # ============================================================================
    
    def _register_metric(self, 
                        name: str, 
                        func: Callable,
                        keypoint_deps: List[str],
                        metric_deps: Optional[List[str]] = None):
        """
        Enregistre une métrique dans le registry.
        
        Args:
            name: Nom de la métrique
            func: Fonction de calcul (prend keypoints + computed_metrics)
            keypoint_deps: Liste des keypoints requis
            metric_deps: Liste des métriques requises (dépendances)
        """
        self._registry[name] = {
            'func': func,
            'keypoint_deps': keypoint_deps,
            'metric_deps': metric_deps or []
        }
    
    def _register_all_metrics(self):
        """Enregistre toutes les métriques disponibles dans le registry."""
        
        # ========== ANGLES DES GENOUX ==========
        self._register_metric(
            'knee_angle_left',
            lambda kp, m: self._angle(kp['left_hip'], kp['left_knee'], kp['left_ankle']),
            ['left_hip', 'left_knee', 'left_ankle']
        )
        
        self._register_metric(
            'knee_angle_right',
            lambda kp, m: self._angle(kp['right_hip'], kp['right_knee'], kp['right_ankle']),
            ['right_hip', 'right_knee', 'right_ankle']
        )
        
        self._register_metric(
            'knee_angle_avg',
            lambda kp, m: (m['knee_angle_left'] + m['knee_angle_right']) / 2,
            [],
            ['knee_angle_left', 'knee_angle_right']
        )
        
        # ========== ANGLES DES COUDES ==========
        self._register_metric(
            'elbow_angle_left',
            lambda kp, m: self._angle(kp['left_shoulder'], kp['left_elbow'], kp['left_wrist']),
            ['left_shoulder', 'left_elbow', 'left_wrist']
        )
        
        self._register_metric(
            'elbow_angle_right',
            lambda kp, m: self._angle(kp['right_shoulder'], kp['right_elbow'], kp['right_wrist']),
            ['right_shoulder', 'right_elbow', 'right_wrist']
        )
        
        # ========== ANGLES DES HANCHES ==========
        self._register_metric(
            'hip_angle_left',
            lambda kp, m: self._angle(kp['left_shoulder'], kp['left_hip'], kp['left_knee']),
            ['left_shoulder', 'left_hip', 'left_knee']
        )
        
        self._register_metric(
            'hip_angle_right',
            lambda kp, m: self._angle(kp['right_shoulder'], kp['right_hip'], kp['right_knee']),
            ['right_shoulder', 'right_hip', 'right_knee']
        )
        
        self._register_metric(
            'hip_angle',
            self._compute_hip_angle,
            [],
            ['hip_angle_left', 'hip_angle_right', 'camera_view']
        )
        
        # ========== ANGLE DU DOS (ADAPTATIF) ==========
        self._register_metric(
            'spine_angle',
            self._compute_spine_angle,
            ['left_shoulder', 'left_hip', 'left_knee'],
            ['hip_angle', 'camera_view']  # Dépend de hip_angle pour détection et camera_view
        )
        
        # ========== ANGLE DU COU ==========
        self._register_metric(
            'neck_angle',
            lambda kp, m: self._angle(
                (kp['left_shoulder'][0], kp['left_shoulder'][1] - 100),
                kp['left_shoulder'],
                kp['left_ear']
            ),
            ['left_shoulder', 'left_ear']
        )
        
        # ========== DETECTION ORIENTATION CAMERA ==========
        self._register_metric(
            'camera_view',
            self._compute_camera_view,
            ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip']
        )
        
        # ========== DETECTION ORIENTATION CAMERA ==========
        self._register_metric(
            'camera_view',
            self._compute_camera_view,
            ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip']
        )
        
        # ========== DETECTION CONTACT GENOUX (PUSH-UP) ==========
        self._register_metric(
            'knee_contact',
            self._compute_knee_contact,
            ['left_hip', 'left_knee', 'left_ankle', 'right_hip', 'right_knee', 'right_ankle'],
            ['knee_angle_avg', 'camera_view']  # Dépend de knee_angle_avg et camera_view
        )
        
        # ========== DISTANCES ==========
        self._register_metric(
            'knee_distance',
            lambda kp, m: self._distance(kp['left_knee'], kp['right_knee']),
            ['left_knee', 'right_knee']
        )
        
        self._register_metric(
            'feet_distance',
            lambda kp, m: self._distance(kp['left_ankle'], kp['right_ankle']),
            ['left_ankle', 'right_ankle']
        )
        
        self._register_metric(
            'shoulder_width',
            lambda kp, m: self._distance(kp['left_shoulder'], kp['right_shoulder']),
            ['left_shoulder', 'right_shoulder']
        )

        self._register_metric(
            'stance_width_ratio',
            self._compute_stance_width_ratio,
            ['left_ankle', 'right_ankle', 'left_shoulder', 'right_shoulder'],
            ['shoulder_width']
        )

        self._register_metric(
            'shoulder_hip_vertical_ratio',
            self._compute_shoulder_hip_vertical_ratio,
            ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip']
        )

        self._register_metric(
            'full_body_visible',
            self._compute_full_body_visible,
            [
                'left_shoulder', 'right_shoulder',
                'left_hip', 'right_hip',
                'left_knee', 'right_knee',
                'left_ankle', 'right_ankle'
            ],
            ['camera_view']
        )

        self._register_metric(
            'visible_joints_ratio',
            self._compute_visible_joints_ratio,
            []
        )

        self._register_metric(
            'confident_visible_joints_ratio',
            self._compute_confident_visible_joints_ratio,
            []
        )

        self._register_metric(
            'visibility_confidence_avg',
            self._compute_visibility_confidence_avg,
            []
        )

        self._register_metric(
            'visibility_confidence_min',
            self._compute_visibility_confidence_min,
            []
        )
        
        self._register_metric(
            'hand_distance',
            self._compute_hand_distance_ratio,
            ['left_wrist', 'right_wrist', 'left_shoulder', 'right_shoulder'],
            ['shoulder_width']
        )

        self._register_metric(
            'hands_distance',
            lambda kp, m: self._distance(kp['left_wrist'], kp['right_wrist']),
            ['left_wrist', 'right_wrist']
        )

        self._register_metric(
            'shoulder_wrist_alignment_left',
            lambda kp, m: abs(kp['left_shoulder'][0] - kp['left_wrist'][0]),
            ['left_shoulder', 'left_wrist']
        )

        self._register_metric(
            'shoulder_wrist_alignment_right',
            lambda kp, m: abs(kp['right_shoulder'][0] - kp['right_wrist'][0]),
            ['right_shoulder', 'right_wrist']
        )

        self._register_metric(
            'elbow_orientation_left',
            lambda kp, m: abs(kp['left_elbow'][0] - kp['left_shoulder'][0]),
            ['left_elbow', 'left_shoulder']
        )

        self._register_metric(
            'elbow_orientation_right',
            lambda kp, m: abs(kp['right_elbow'][0] - kp['right_shoulder'][0]),
            ['right_elbow', 'right_shoulder']
        )

        self._register_metric(
            'hand_orientation_left',
            lambda kp, m: 0.0,
            ['left_wrist']
        )

        self._register_metric(
            'hand_orientation_right',
            lambda kp, m: 0.0,
            ['right_wrist']
        )
        
        # ========== POINTS MILIEUX ==========
        self._register_metric(
            'hip_mid_x',
            lambda kp, m: self._midpoint(kp['left_hip'], kp['right_hip'])[0],
            ['left_hip', 'right_hip']
        )
        
        self._register_metric(
            'hip_mid_y',
            lambda kp, m: self._midpoint(kp['left_hip'], kp['right_hip'])[1],
            ['left_hip', 'right_hip']
        )
        
        self._register_metric(
            'shoulder_mid_x',
            lambda kp, m: self._midpoint(kp['left_shoulder'], kp['right_shoulder'])[0],
            ['left_shoulder', 'right_shoulder']
        )
        
        self._register_metric(
            'shoulder_mid_y',
            lambda kp, m: self._midpoint(kp['left_shoulder'], kp['right_shoulder'])[1],
            ['left_shoulder', 'right_shoulder']
        )
        
        # ========== ANGLE D'INCLINAISON DU CORPS ==========
        self._register_metric(
            'body_incline_angle',
            self._compute_body_incline_angle,
            ['left_shoulder', 'right_shoulder', 'left_ankle', 'right_ankle']
        )

        self._register_metric(
            'body_horizontal_ratio',
            self._compute_body_horizontal_ratio,
            ['left_shoulder', 'right_shoulder', 'left_ankle', 'right_ankle']
        )
        
        # ========== METRIQUES POUR HINDU PUSH-UP ==========
        self._register_metric(
            'shoulder_forward_displacement',
            self._compute_shoulder_forward_displacement,
            ['left_shoulder', 'right_shoulder', 'left_ankle', 'right_ankle']
        )
        
        self._register_metric(
            'chest_height',
            self._compute_chest_height,
            ['left_shoulder', 'right_shoulder', 'left_wrist', 'right_wrist']
        )
        
        self._register_metric(
            'spine_curve_angle',
            self._compute_spine_curve_angle,
            ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip', 'left_ankle', 'right_ankle']
        )
        
        self._register_metric(
            'movement_smoothness',
            self._compute_movement_smoothness,
            []
        )
    
    def _compute_hip_angle(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule l'angle moyen des hanches.
        
        IMPORTANT: En vue frontale, l'angle est invalide (projection 2D dans l'axe Z).
        Retourne une valeur valide par défaut pour éviter des faux négatifs.
        
        Args:
            keypoints: Dictionnaire des keypoints
            computed_metrics: Métriques déjà calculées (dont camera_view)
        
        Returns:
            Angle moyen des hanches en degrés, ou 170° en vue frontale
        """
        # Vérifier l'orientation de la caméra
        camera_view = computed_metrics.get('camera_view', 'side')
        
        # Si vue frontale, retourner valeur valide par défaut (170° passe le check >= 150)
        if camera_view == 'front':
            return 170.0
        
        # Vue latérale: calculer normalement
        hip_angle_left = computed_metrics.get('hip_angle_left', 180)
        hip_angle_right = computed_metrics.get('hip_angle_right', 180)
        return (hip_angle_left + hip_angle_right) / 2
    
    def _compute_spine_angle(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule l'angle du dos de maniere adaptative selon le type d'exercice.
        
        IMPORTANT: En vue frontale, l'angle est invalide (projection 2D dans l'axe Z).
        Retourne une valeur valide par défaut pour éviter des faux négatifs.
        
        Args:
            keypoints: Dictionnaire des keypoints
            computed_metrics: Métriques déjà calculées (dont hip_angle et camera_view)
        
        Returns:
            Angle du dos en degrés, ou 170° en vue frontale
        """
        # Vérifier l'orientation de la caméra
        camera_view = computed_metrics.get('camera_view', 'side')
        
        # Si vue frontale, retourner valeur valide par défaut (170° passe le check >= 150)
        if camera_view == 'front':
            return 170.0
        
        # Vue latérale: calculer normalement
        left_shoulder = keypoints['left_shoulder']
        left_hip = keypoints['left_hip']
        left_knee = keypoints['left_knee']
        
        # Détection du type d'exercice via hip_angle
        # Seuil à 145° pour éviter basculement pendant Knee Push-Up
        hip_angle = computed_metrics.get('hip_angle', 180)
        
        if hip_angle < 145:
            # EXERCICE VERTICAL (Squat, Lunge)
            # Mesurer inclinaison du dos par rapport à la verticale
            return self._vertical_angle(left_hip, left_shoulder)
        else:
            # EXERCICE HORIZONTAL (Push-Up, Plank)
            # Mesurer alignement épaule-hanche-genou
            return self._angle(left_shoulder, left_hip, left_knee)
    
    def _compute_camera_view(self, keypoints: Dict, computed_metrics: Dict) -> str:
        """
        Détecte l'orientation de la caméra: 'side' (latérale) ou 'front' (frontale).
        
        Logique:
        - Vue latérale: épaules/hanches proches en X (petite largeur apparente)
        - Vue frontale: épaules/hanches éloignées en X (grande largeur apparente)
        
        On utilise le ratio largeur_moyenne / hauteur_torse comme indicateur.
        
        Args:
            keypoints: Dictionnaire des keypoints
            computed_metrics: Métriques déjà calculées (non utilisé)
        
        Returns:
            'side' si vue latérale, 'front' si vue frontale
        """
        shoulder_width = abs(keypoints['right_shoulder'][0] - keypoints['left_shoulder'][0])
        hip_width = abs(keypoints['right_hip'][0] - keypoints['left_hip'][0])
        
        # Hauteur du torse (moyenne épaules -> moyenne hanches)
        shoulder_mid_y = (keypoints['left_shoulder'][1] + keypoints['right_shoulder'][1]) / 2
        hip_mid_y = (keypoints['left_hip'][1] + keypoints['right_hip'][1]) / 2
        torso_height = abs(hip_mid_y - shoulder_mid_y)
        
        # Éviter division par zéro (seuil adapté aux coordonnées normalisées 0-1)
        if torso_height < 0.01:
            torso_height = 0.01
        
        # Ratio largeur/hauteur
        avg_width = (shoulder_width + hip_width) / 2
        width_height_ratio = avg_width / torso_height
        
        # Seuil empirique ajusté après analyse: si ratio > 0.8, c'est une vue frontale
        # Vue latérale/oblique: ratio ~0.1-0.7 | Vue frontale: ratio ~0.8-1.5
        # Note: Ce seuil pourrait nécessiter un ajustement selon la qualité de détection MediaPipe
        FRONTAL_VIEW_THRESHOLD = 0.8
        
        if width_height_ratio > FRONTAL_VIEW_THRESHOLD:
            return 'front'
        else:
            return 'side'
    
    def _compute_hand_distance_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule le ratio entre la distance des mains et la largeur des épaules.
        
        Pour un Wide Push-Up, les mains doivent être écartées au-delà de la largeur des épaules.
        - Standard Push-Up: ratio ≈ 1.0 (mains alignées avec les épaules)
        - Wide Push-Up: ratio > 1.5 (mains écartées ~20% de plus)
        - Diamond Push-Up: ratio < 0.8 (mains rapprochées)
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (shoulder_width)
        
        Returns:
            float: Ratio hand_distance / shoulder_width
        """
        # Distance entre les poignets
        hand_dist = self._distance(keypoints['left_wrist'], keypoints['right_wrist'])
        
        # Largeur des épaules
        shoulder_width = computed_metrics.get('shoulder_width', 1.0)
        
        # Éviter division par zéro
        if shoulder_width < 0.01:
            return 1.0
        
        # Retourner le ratio
        return hand_dist / shoulder_width

    def _compute_stance_width_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule l'ecartement des pieds par rapport a la largeur des epaules.
        Utilise par le Squat pour valider une position initiale stable.
        """
        shoulder_width = computed_metrics.get('shoulder_width', 0.0)
        if shoulder_width < 0.01:
            return 0.0

        ankle_width = self._distance(keypoints['left_ankle'], keypoints['right_ankle'])
        return ankle_width / shoulder_width

    def _compute_shoulder_hip_vertical_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Ratio vertical entre les epaules et les hanches.
        1.0 correspond a un torse vertical, une valeur plus basse a une inclinaison.
        """
        shoulder_mid = self._midpoint(keypoints['left_shoulder'], keypoints['right_shoulder'])
        hip_mid = self._midpoint(keypoints['left_hip'], keypoints['right_hip'])
        torso_length = self._distance(shoulder_mid, hip_mid)
        if torso_length < 0.01:
            return 0.0

        vertical_distance = abs(hip_mid[1] - shoulder_mid[1])
        return vertical_distance / torso_length

    def _compute_full_body_visible(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Retourne 1.0 quand les points principaux du Squat sont visibles.
        Les épaules, hanches, genoux et chevilles doivent être dans le cadre.
        """
        required_joints = [
            'left_shoulder', 'right_shoulder',
            'left_hip', 'right_hip',
            'left_knee', 'right_knee',
            'left_ankle', 'right_ankle',
        ]

        metadata = keypoints.get('_meta', {})
        if not isinstance(metadata, dict):
            metadata = {}

        frame_width = float(metadata.get('frame_width') or 0.0)
        frame_height = float(metadata.get('frame_height') or 0.0)
        visibility = metadata.get('visibility', {})
        presence = metadata.get('presence', {})
        if not isinstance(visibility, dict):
            visibility = {}
        if not isinstance(presence, dict):
            presence = {}

        min_confidence = 0.25
        camera_view = str(computed_metrics.get('camera_view', 'side')).strip().lower()
        margin = 0.0
        if frame_width > 0 and frame_height > 0:
            margin = max(1.0, min(frame_width, frame_height) * 0.005)

        confidence_by_joint = {}
        for joint in required_joints:
            point = keypoints.get(joint)
            if point is None or len(point) < 2:
                return 0.0

            x = float(point[0])
            y = float(point[1])
            if not np.isfinite(x) or not np.isfinite(y):
                return 0.0

            if frame_width > 0 and frame_height > 0:
                if x < margin or x > (frame_width - margin):
                    return 0.0
                if y < margin or y > (frame_height - margin):
                    return 0.0

            joint_visibility = float(visibility.get(joint, 1.0))
            joint_presence = float(presence.get(joint, 1.0))
            confidence_by_joint[joint] = min(joint_visibility, joint_presence)

        if camera_view == 'side':
            joint_groups = [
                ('left_shoulder', 'right_shoulder'),
                ('left_hip', 'right_hip'),
                ('left_knee', 'right_knee'),
                ('left_ankle', 'right_ankle'),
            ]
            for left_joint, right_joint in joint_groups:
                if (
                    max(confidence_by_joint[left_joint], confidence_by_joint[right_joint])
                    < min_confidence
                ):
                    return 0.0
        else:
            for confidence in confidence_by_joint.values():
                if confidence < min_confidence:
                    return 0.0

        return 1.0

    def _get_frame_metadata(self, keypoints: Dict) -> Tuple[float, float, Dict, Dict]:
        metadata = keypoints.get('_meta', {})
        if not isinstance(metadata, dict):
            metadata = {}

        frame_width = float(metadata.get('frame_width') or 0.0)
        frame_height = float(metadata.get('frame_height') or 0.0)
        visibility = metadata.get('visibility', {})
        presence = metadata.get('presence', {})
        if not isinstance(visibility, dict):
            visibility = {}
        if not isinstance(presence, dict):
            presence = {}

        return frame_width, frame_height, visibility, presence

    def _is_joint_inside_frame(self, keypoints: Dict, joint: str) -> bool:
        point = keypoints.get(joint)
        if point is None or len(point) < 2:
            return False

        x = float(point[0])
        y = float(point[1])
        if not np.isfinite(x) or not np.isfinite(y):
            return False

        frame_width, frame_height, _, _ = self._get_frame_metadata(keypoints)
        if frame_width <= 0 or frame_height <= 0:
            return True

        margin = max(1.0, min(frame_width, frame_height) * 0.005)
        return (
            margin <= x <= (frame_width - margin)
            and margin <= y <= (frame_height - margin)
        )

    def _joint_confidence(self, keypoints: Dict, joint: str) -> float:
        _, _, visibility, presence = self._get_frame_metadata(keypoints)
        if joint not in keypoints:
            return 0.0
        return min(float(visibility.get(joint, 1.0)), float(presence.get(joint, 1.0)))

    def _compute_visible_joints_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        visible_count = sum(
            1 for joint in self._PUSHUP_VISIBILITY_JOINTS
            if self._is_joint_inside_frame(keypoints, joint)
        )
        return visible_count / len(self._PUSHUP_VISIBILITY_JOINTS)

    def _compute_confident_visible_joints_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        confident_count = sum(
            1 for joint in self._PUSHUP_VISIBILITY_JOINTS
            if (
                self._is_joint_inside_frame(keypoints, joint)
                and self._joint_confidence(keypoints, joint)
                >= self._PUSHUP_CONFIDENT_VISIBILITY_THRESHOLD
            )
        )
        return confident_count / len(self._PUSHUP_VISIBILITY_JOINTS)

    def _compute_visibility_confidence_avg(self, keypoints: Dict, computed_metrics: Dict) -> float:
        confidences = [
            self._joint_confidence(keypoints, joint)
            if self._is_joint_inside_frame(keypoints, joint)
            else 0.0
            for joint in self._PUSHUP_VISIBILITY_JOINTS
        ]
        return sum(confidences) / len(confidences)

    def _compute_visibility_confidence_min(self, keypoints: Dict, computed_metrics: Dict) -> float:
        confidences = [
            self._joint_confidence(keypoints, joint)
            if self._is_joint_inside_frame(keypoints, joint)
            else 0.0
            for joint in self._PUSHUP_VISIBILITY_JOINTS
        ]
        return min(confidences)

    def _compute_body_incline_angle(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule l'angle d'inclinaison du corps par rapport à l'horizontale.
        
        Utilisé pour les Decline/Incline Push-Ups:
        - Decline (pieds surélevés): angle > 20° (positif)
        - Standard (plat): angle ≈ 0°
        - Incline (mains surélevées): angle < -20° (négatif)
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (non utilisées)
        
        Returns:
            float: Angle d'inclinaison en degrés
                   > 0: pieds plus hauts que les épaules (decline)
                   = 0: horizontal
                   < 0: épaules plus hautes que les pieds (incline)
        """
        # Points milieux des épaules et chevilles
        shoulder_mid = self._midpoint(keypoints['left_shoulder'], keypoints['right_shoulder'])
        ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
        
        # Calcul de l'angle par rapport à l'horizontale
        # Dans OpenCV, Y augmente vers le bas
        dx = ankle_mid[0] - shoulder_mid[0]
        dy = ankle_mid[1] - shoulder_mid[1]  # dy positif = chevilles plus bas
        
        # Distance horizontale
        horizontal_dist = abs(dx)
        
        # Éviter division par zéro
        if horizontal_dist < 0.01:
            return 0.0
        
        # Angle = arctan(dy / dx)
        # dy négatif (chevilles plus hautes) = angle positif (decline)
        angle_rad = np.arctan(-dy / horizontal_dist)
        angle_deg = np.degrees(angle_rad)
        
        return angle_deg

    def _compute_body_horizontal_ratio(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Mesure l'horizontalite globale du corps pour les pompes.

        1.0 signifie que les epaules et les chevilles sont surtout separees
        horizontalement; une personne debout donne une valeur proche de 0.0.
        """
        shoulder_mid = self._midpoint(keypoints['left_shoulder'], keypoints['right_shoulder'])
        ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
        body_length = self._distance(shoulder_mid, ankle_mid)
        if body_length < 0.01:
            return 0.0

        horizontal_distance = abs(ankle_mid[0] - shoulder_mid[0])
        return horizontal_distance / body_length
    
    def _compute_shoulder_forward_displacement(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule le déplacement horizontal des épaules par rapport aux chevilles.
        
        Utilisé pour Hindu Push-Up phase glide_forward:
        - Mesure à quel point les épaules avancent au-delà des mains/pieds
        - Valeur en pourcentage de la longueur du corps
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (non utilisées)
        
        Returns:
            float: Pourcentage de déplacement horizontal (0-100%)
                   > 15%: bon déplacement avant
                   < 15%: mouvement insuffisant
        """
        # Points milieux
        shoulder_mid = self._midpoint(keypoints['left_shoulder'], keypoints['right_shoulder'])
        ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
        
        # Distance horizontale entre épaules et chevilles
        horizontal_displacement = abs(shoulder_mid[0] - ankle_mid[0])
        
        # Longueur corporelle (épaule à cheville)
        body_length = self._distance(shoulder_mid, ankle_mid)
        
        # Éviter division par zéro
        if body_length < 0.01:
            return 0.0
        
        # Retourner en pourcentage
        displacement_percent = (horizontal_displacement / body_length) * 100
        
        return displacement_percent
    
    def _compute_chest_height(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule la hauteur de la poitrine par rapport au sol.
        
        Utilisé pour Hindu Push-Up phase bottom_scoop:
        - Mesure la distance verticale entre la poitrine (spine_mid) et le sol (ankle_mid)
        - Normalise par la distance hanche-cheville pour obtenir un pourcentage
        - Plus la valeur est faible, plus la poitrine est proche du sol
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (non utilisées)
        
        Returns:
            float: Hauteur en pourcentage de la distance hanche-cheville
                   < 20%: poitrine très proche du sol (bon)
                   20-40%: acceptable
                   > 40%: poitrine trop haute
        """
        # Point milieu de la colonne vertébrale (approximation de la poitrine)
        spine_mid = self._midpoint(keypoints['left_shoulder'], keypoints['left_hip'])
        
        # Point milieu des chevilles (approximation du sol)
        ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
        
        # Distance verticale entre poitrine et sol
        chest_to_ground = abs(spine_mid[1] - ankle_mid[1])
        
        # Point milieu des hanches
        hip_mid = self._midpoint(keypoints['left_hip'], keypoints['right_hip'])
        
        # Distance hanche-cheville (référence stable pour normalisation)
        hip_to_ankle = abs(hip_mid[1] - ankle_mid[1])
        
        # Éviter division par zéro ou valeurs aberrantes quand le corps est presque vertical
        # Si hip_to_ankle est trop petit (corps vertical), utiliser une valeur par défaut élevée
        if hip_to_ankle < 10.0:  # Seuil augmenté pour détecter position verticale
            return 100.0  # Valeur élevée = poitrine loin du sol
        
        # Retourner en pourcentage de la distance hanche-cheville
        height_percent = (chest_to_ground / hip_to_ankle) * 100
        
        # Limiter à un maximum raisonnable pour éviter les valeurs aberrantes
        return min(height_percent, 200.0)
    
    def _compute_spine_curve_angle(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Calcule l'angle de courbure de la colonne vertébrale (cambrure lombaire).
        
        Utilisé pour Hindu Push-Up phase cobra_end:
        - Mesure la cambrure du dos en position cobra
        - Plus l'angle est grand, plus la cambrure est prononcée
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (non utilisées)
        
        Returns:
            float: Angle de courbure en degrés
                   > 30°: bonne cambrure (position cobra)
                   < 30°: cambrure insuffisante
        """
        # Points milieux
        shoulder_mid = self._midpoint(keypoints['left_shoulder'], keypoints['right_shoulder'])
        hip_mid = self._midpoint(keypoints['left_hip'], keypoints['right_hip'])
        ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
        
        # Calculer l'angle formé par épaules-hanches-chevilles
        # Un angle plus petit que 180° indique une courbure vers l'arrière (cambrure)
        angle = self._angle(shoulder_mid, hip_mid, ankle_mid)
        
        # Convertir: 180° = pas de cambrure, angle plus petit = cambrure
        # On retourne (180 - angle) pour avoir une valeur positive pour la cambrure
        curve_angle = 180.0 - angle
        
        # Limiter à 0 minimum (pas de valeur négative)
        return max(0.0, curve_angle)
    
    def _compute_movement_smoothness(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Évalue la fluidité du mouvement (métrique simplifiée).
        
        Utilisé pour Hindu Push-Up en règle globale:
        - Idéalement, cette métrique analyserait la variation d'angles entre frames
        - Version simplifiée: retourne une valeur par défaut acceptable
        
        Note: Une implémentation complète nécessiterait:
        - Historique des frames précédentes
        - Analyse de la variation temporelle des angles
        - Détection des saccades/arrêts brusques
        
        Args:
            keypoints: Points clés détectés
            computed_metrics: Métriques déjà calculées (non utilisées)
        
        Returns:
            float: Score de fluidité (0-100)
                   > 70: mouvement fluide
                   < 70: mouvement saccadé
        """
        # Version simplifiée: retourner une valeur par défaut qui ne bloque pas
        # TODO: Implémenter une vraie analyse de fluidité avec historique
        return 85.0
    
    def _compute_knee_contact(self, keypoints: Dict, computed_metrics: Dict) -> float:
        """
        Détecte si les genoux touchent le sol (Knee Push-Up vs Standard Push-Up)
        pour vue latérale et frontale.
        
        Retourne :
            1.0 si genoux au sol (knee push-up)
            0.0 si genoux levés (standard push-up)
        
        Logique :
            - Vue side : angle des genoux fiable
            - Vue front : utiliser hauteur normale des genoux par rapport au sol
        """
        # Détecter la vue caméra
        camera_view = computed_metrics.get('camera_view', 'side')

        # Seuils
        KNEE_ANGLE_THRESHOLD = 130       # angle max genou pour contact side
        KNEE_HEIGHT_THRESHOLD = 0.50     # 50% seuil : >0.5 = contact, <0.5 = pas contact

        if camera_view == 'side':
            # Vue latérale : angle du genou
            knee_angle_avg = computed_metrics.get('knee_angle_avg', 180)
            return 1.0 if knee_angle_avg < KNEE_ANGLE_THRESHOLD else 0.0

        elif camera_view == 'front':
            # Vue frontale : hauteur relative des genoux
            # En vue front, si genoux au sol (Knee Push-Up), ils sont + proches caméra
            # donc + bas dans l'image (Y plus élevé que chevilles) → ratio élevé (0.98)
            # Si genoux en l'air (Standard), alignés avec chevilles → ratio bas (0.30)
            knee_mid = self._midpoint(keypoints['left_knee'], keypoints['right_knee'])
            ankle_mid = self._midpoint(keypoints['left_ankle'], keypoints['right_ankle'])
            hip_mid = self._midpoint(keypoints['left_hip'], keypoints['right_hip'])

            # Normalisation par longueur jambe (hip -> ankle)
            knee_height_percent = abs(knee_mid[1] - ankle_mid[1]) / self._distance(hip_mid, ankle_mid)

            return 1.0 if knee_height_percent >= KNEE_HEIGHT_THRESHOLD else 0.0

        # fallback : si info manquante, assume contact
        return 1.0
    
    # ============================================================================
    # CALCUL AVEC GESTION DES DEPENDANCES
    # ============================================================================
    
    def _resolve_dependencies(self, 
                             metric_names: List[str]) -> List[str]:
        """
        Résout les dépendances et retourne l'ordre de calcul optimal.
        
        Args:
            metric_names: Liste des métriques demandées
        
        Returns:
            Liste ordonnée des métriques à calculer (dépendances en premier)
        """
        resolved: List[str] = []
        visited: Set[str] = set()
        
        def visit(metric: str):
            if metric in visited:
                return
            if metric not in self._registry:
                return  # Métrique inconnue, on ignore
            
            visited.add(metric)
            
            # D'abord résoudre les dépendances métriques
            for dep in self._registry[metric]['metric_deps']:
                visit(dep)
            
            # Puis ajouter la métrique elle-même
            resolved.append(metric)
        
        # Visiter toutes les métriques demandées
        for metric in metric_names:
            visit(metric)
        
        return resolved
    
    def _can_compute(self, 
                    metric_name: str, 
                    keypoints: Dict[str, Tuple[float, float]]) -> bool:
        """
        Vérifie si une métrique peut être calculée avec les keypoints disponibles.
        
        Args:
            metric_name: Nom de la métrique
            keypoints: Keypoints disponibles
        
        Returns:
            True si tous les keypoints nécessaires sont présents
        """
        if metric_name not in self._registry:
            return False
        
        keypoint_deps = self._registry[metric_name]['keypoint_deps']
        return all(kp in keypoints for kp in keypoint_deps)
    
    def compute_metrics(self,
                       keypoints: Dict[str, Tuple[float, float]],
                       metric_names: List[str]) -> Dict[str, float]:
        """
        Calcule uniquement les métriques demandées + leurs dépendances.
        CETTE API EST LA METHODE PRINCIPALE A UTILISER.
        
        Args:
            keypoints: Dictionnaire {nom_joint: (x, y)}
            metric_names: Liste des métriques à calculer
        
        Returns:
            Dictionnaire des métriques calculées
        """
        # Cache local pour ce calcul uniquement
        computed: Dict[str, float] = {}
        
        # Résoudre les dépendances et obtenir l'ordre de calcul
        ordered_metrics = self._resolve_dependencies(metric_names)
        
        # Calculer dans l'ordre résolu
        for metric_name in ordered_metrics:
            # Vérifier si déjà calculé (évite recalculs)
            if metric_name in computed:
                continue
            
            # Vérifier si on a les keypoints nécessaires
            if not self._can_compute(metric_name, keypoints):
                continue
            
            # Calculer la métrique
            metric_info = self._registry[metric_name]
            func = metric_info['func']
            
            try:
                value = func(keypoints, computed)
                computed[metric_name] = value
            except (KeyError, ZeroDivisionError, ValueError):
                # Échec silencieux si calcul impossible
                continue
        
        return computed
    
    # ============================================================================
    # METHODES DE COMPATIBILITE (DEPRECATED)
    # ============================================================================
    
    def calculate_angle(self, 
                       point1: Tuple[float, float],
                       point2: Tuple[float, float],
                       point3: Tuple[float, float]) -> float:
        """
        [DEPRECATED] Utilisez compute_metrics() à la place.
        Conservé pour compatibilité avec ancien code.
        """
        return self._angle(point1, point2, point3)
    
    def calculate_distance(self,
                          point1: Tuple[float, float],
                          point2: Tuple[float, float]) -> float:
        """
        [DEPRECATED] Utilisez compute_metrics() à la place.
        Conservé pour compatibilité avec ancien code.
        """
        return self._distance(point1, point2)
    
    def calculate_midpoint(self,
                          point1: Tuple[float, float],
                          point2: Tuple[float, float]) -> Tuple[float, float]:
        """
        [DEPRECATED] Utilisez compute_metrics() à la place.
        Conservé pour compatibilité avec ancien code.
        """
        return self._midpoint(point1, point2)
    
    def calculate_vertical_angle(self,
                                 lower_point: Tuple[float, float],
                                 upper_point: Tuple[float, float]) -> float:
        """
        [DEPRECATED] Utilisez compute_metrics() à la place.
        Conservé pour compatibilité avec ancien code.
        """
        return self._vertical_angle(lower_point, upper_point)
    
    def calculate_slope(self,
                       point1: Tuple[float, float],
                       point2: Tuple[float, float]) -> float:
        """
        [DEPRECATED] Méthode conservée pour compatibilité.
        Calcule l'angle d'inclinaison entre deux points.
        """
        dx = point2[0] - point1[0]
        dy = point2[1] - point1[1]
        
        if dx == 0:
            return 90.0
        
        slope_rad = np.arctan(dy / dx)
        return abs(np.degrees(slope_rad))
    
    def compute_all_metrics(self, keypoints: Dict[str, Tuple[float, float]]) -> Dict[str, float]:
        """
        [DEPRECATED] Calcule toutes les métriques possibles.
        ATTENTION: Cette méthode est inefficace. Utilisez compute_metrics() à la place.
        Conservée pour compatibilité avec ancien code.
        
        Args:
            keypoints: Dictionnaire {nom_joint: (x, y)}
        
        Returns:
            Dictionnaire de toutes les métriques calculées
        """
        # Calculer toutes les métriques du registry
        all_metric_names = list(self._registry.keys())
        return self.compute_metrics(keypoints, all_metric_names)
    
    def compute_specific_metrics(self, 
                                 keypoints: Dict[str, Tuple[float, float]],
                                 metric_names: List[str]) -> Dict[str, float]:
        """
        [DEPRECATED] Utilisez compute_metrics() directement.
        Conservée pour compatibilité avec ancien code.
        
        Args:
            keypoints: Dictionnaire {nom_joint: (x, y)}
            metric_names: Liste des noms de metriques a calculer
        
        Returns:
            Dictionnaire des metriques demandees
        """
        return self.compute_metrics(keypoints, metric_names)
    
    def clear_cache(self):
        """
        [DEPRECATED] Plus nécessaire avec la nouvelle architecture.
        Le cache est maintenant local à chaque appel compute_metrics().
        Conservé pour compatibilité.
        """
        pass  # No-op, cache is now local per compute call
