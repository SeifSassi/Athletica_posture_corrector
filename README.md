# VirtuCoach - Système d'Analyse d'Exercices en Temps Réel

## 🎯 Vue d'ensemble

**VirtuCoach** est un système générique d'analyse biomécanique d'exercices sportifs en temps réel. Il utilise la vision par ordinateur (MediaPipe), l'évaluation par règles, et MongoDB pour offrir un feedback immédiat sur la qualité des mouvements.

### Principe clé

**Ajouter un nouvel exercice = Ajouter un document MongoDB** (aucun code à modifier !)

### Fonctionnalités principales

- ✅ **Détection de pose en temps réel** (MediaPipe/MoveNet)
- ✅ **Évaluation biomécanique par phases** (stand, down, bottom, up)
- ✅ **Feedback visuel et audio** (squelette coloré, messages vocaux)
- ✅ **Architecture 100% générique** (tout configurable via MongoDB)
- ✅ **Menu interactif graphique** (sélection d'exercices par clic)
- ✅ **Support multi-exercices** (Squat, Pompe, Planche, et plus)

## 🏗️ Architecture

### Pipeline de traitement

```
Camera → Pose Estimation → Phase Detection → Feature Extraction → Rule Engine → Feedback
            (MediaPipe)      (Angle joint)     (Angles/Distances)    (MongoDB)     (Visuel + Audio)
```

### Architecture Clean

```
infrastructure/          # Composants techniques (camera, pose, database)
  ├── camera/           # Capture vidéo webcam
  ├── pose/             # Détection MediaPipe/MoveNet
  └── database/         # MongoDB (exercises + rules)

core/                   # Logique métier (évaluation, comptage)
  ├── evaluation_engine.py   # Moteur d'évaluation principal
  └── rep_counter.py         # Compteur de répétitions

services/               # Services utilisateur (feedback, UI)
  ├── feedback_manager.py    # Feedback visuel + audio
  └── ui/                    # Interface utilisateur (menu)
```

### Système générique

Le système charge **dynamiquement** depuis MongoDB :

- **Phases de l'exercice** (stand, down, bottom, up, plank, etc.)
- **Logique de détection** (joint à mesurer : knee, elbow, hip, etc.)
- **Seuils de phase** (angles de déclenchement : 140°, 100°, etc.)
- **Règles d'évaluation** (conditions par phase : dos droit, genoux alignés, etc.)
- **Configuration feedback** (couleurs, messages audio, sévérité)

## 🗄️ Base de données MongoDB

### Collections

**`exercises`** - Configuration des exercices

- Nom, famille (Upper/Lower Body, Core)
- Phases définies (noms + affichage)
- Configuration de détection (joint, seuils)
- Liste des règles associées

**`rules`** - Règles biomécaniques

- Exercice associé
- Phase d'application (stand, bottom, etc.)
- Condition d'évaluation (angle >= 140, etc.)
- Message d'erreur
- Sévérité (high, medium, low)

### Exercices disponibles

- **Squat** (Lower Body) - Flexion-Extension des jambes
- **Pompe** (Upper Body) - Flexion-Extension des bras
- **Planche** (Core) - Gainage isométrique

## 🎮 Interface utilisateur

### Menu graphique automatique

Au lancement (`python main.py`), un **menu visuel** s'affiche dans une fenêtre :

- 🖱️ **Cliquez** sur un exercice pour le sélectionner
- ⌨️ **Flèches Haut/Bas** + Entrée pour naviguer au clavier
- 🔢 **Touches 1-9** pour sélection rapide
- ❌ **Q ou Échap** pour quitter

### Affichage pendant l'exercice

- Squelette en temps réel (vert = correct, rouge = incorrect)
- Phase actuelle (Position debout, Descente, etc.)
- Compteurs : Répétitions correctes / incorrectes
- Messages d'erreur par phase
- FPS counter

### Contrôles

- **Q** : Quitter l'exercice
- **P** : Pause/Reprise

## 🚀 Installation et configuration

### 1. Prérequis

- Python 3.8+
- Webcam fonctionnelle
- Compte MongoDB Atlas gratuit (512MB)
- Windows/Linux/MacOS

### 2. Cloner et installer les dépendances

```powershell
# Cloner le projet
git clone https://github.com/votre-repo/virtucoach.git
cd virtucoach

# Créer un environnement virtuel
python -m venv venv

# Activer l'environnement virtuel
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Linux/Mac:
source venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt
```

### 3. Configuration MongoDB Atlas (5 minutes)

#### Étape 3.1 : Créer un compte gratuit

1. Aller sur https://www.mongodb.com/cloud/atlas/register
2. Créer un compte (email + mot de passe)
3. Vérifier votre email

#### Étape 3.2 : Créer un cluster gratuit

1. Cliquer **"Build a Database"**
2. Choisir **"M0 FREE"** (Shared)
3. Provider : **AWS** (recommandé)
4. Région : Europe - Frankfurt (ou proche de vous)
5. Cliquer **"Create Cluster"** (attendre 3-5 minutes)

#### Étape 3.3 : Créer un utilisateur

1. Menu gauche → **"Database Access"**
2. **"Add New Database User"**
3. Username : `virtucoach_user`
4. Password : Générer un mot de passe fort
   - ⚠️ **COPIER LE MOT DE PASSE !**
5. Privileges : **"Read and write to any database"**
6. **"Add User"**

#### Étape 3.4 : Autoriser l'accès réseau

1. Menu gauche → **"Network Access"**
2. **"Add IP Address"**
3. **"Allow Access from Anywhere"** (IP: 0.0.0.0/0)
4. **"Confirm"**

#### Étape 3.5 : Récupérer l'URI de connexion

1. Menu **"Database"** → **"Connect"**
2. **"Connect your application"**
3. Driver : **Python**
4. **COPIER** l'URI :
   ```
   mongodb+srv://virtucoach_user:<password>@cluster0.xxxxx.mongodb.net/...
   ```
5. ⚠️ Remplacer `<password>` par votre vrai mot de passe

#### Étape 3.6 : Créer le fichier .env

```powershell
# Copier le template
copy .env.example .env

# Éditer avec votre URI
notepad .env
```

Contenu du fichier `.env` :

```ini
MONGO_URI=mongodb+srv://virtucoach_user:VOTRE_MOT_DE_PASSE@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority
MONGO_DB_NAME=virtucoach_db
```

⚠️ Si votre mot de passe contient des caractères spéciaux, encodez-les :

- `@` → `%40`
- `%` → `%25`

#### Étape 3.7 : Tester la connexion

```powershell
python scripts/test_mongodb_connection.py
```

Résultat attendu : `✓ Connexion établie avec succès !`

#### Étape 3.8 : Migrer les données

```powershell
python scripts/migrate_all_exercises.py
```

Pour synchroniser les sept exercices actuels (y compris la configuration
spéciale du squat) utilisez plutôt :

```powershell
python scripts/sync_exercises.py
```

## ▶️ Utilisation

### Démarrer l'application web (FastAPI)

Depuis la racine du projet, synchronisez les sept exercices fournis vers la
base MongoDB configurée dans `.env` (les anciennes entrées sans danger restent
dans la base, mais ne sont pas proposées dans l'interface) :

```powershell
.\.venv\Scripts\python.exe scripts\sync_exercises.py
```

Lancez ensuite le serveur local :

```powershell
.\scripts\start_all.ps1
```

Ouvrez **http://127.0.0.1:8000/**. L'interface miroir est sur
**http://127.0.0.1:8000/mirror**. MongoDB et une webcam doivent être accessibles.
Le script désactive les callbacks externes de session pour ce lancement local.
Pour utiliser volontairement un backend de session externe, lancez Uvicorn
manuellement après avoir configuré les variables `SESSION_BACKEND_*` dans `.env`.

Arrêtez le serveur avec **Ctrl+C** dans son terminal. N'utilisez
`web/webcam_server.py` que si vous avez explicitement besoin de l'ancien serveur
Flask sur le port 5050.

### Lancer l'application

```powershell
python main.py
```

Un **menu graphique** s'ouvre automatiquement dans une fenêtre. Sélectionnez votre exercice et commencez !

### Commandes disponibles

```powershell
# Lancer avec menu graphique (par défaut)
python main.py

# Lister tous les exercices disponibles
python main.py --list

# Tester la connexion MongoDB
python scripts/test_mongodb_connection.py
```

## ➕ Ajouter un nouvel exercice

### Méthode 1 : Via script Python (Recommandé)

Créer un script Python :

```python
from infrastructure.database.exercise_repository import ExerciseRepository

# Définir l'exercice
exercise = {
    "name": "Curl",
    "family": "Upper Body",
    "movement_type": "Flexion-Extension",
    "description": "Curl biceps avec halteres",

    # Configuration de détection des phases
    "phase_detection": {
        "detection_joint": "elbow",  # Joint à mesurer
        "stand_threshold": 160,       # Bras tendu
        "bottom_threshold": 70        # Bras fléchi
    },

    # Définir les phases
    "phases": [
        {"name": "extended", "display_name": "Bras tendu"},
        {"name": "curling", "display_name": "Flexion"},
        {"name": "contracted", "display_name": "Contracte"},
        {"name": "lowering", "display_name": "Extension"}
    ],

    # Configuration du feedback
    "feedback": {
        "correct_color": "green",
        "incorrect_color": "red",
        "audio_enabled": true
    }
}

# Créer l'exercice
repo = ExerciseRepository()
exercise_id = repo.create_exercise(exercise)
print(f"Exercice cree : {exercise_id}")

# Créer les règles
rules = [
    {
        "exercise_name": "Curl",
        "rule_id": "CURL_ELBOW_POSITION",
        "applies_to": {"phase": "contracted"},
        "joint": "elbow",
        "condition": "elbow_angle_avg <= 80",
        "message": "Flechi completement le bras",
        "severity": "medium"
    },
    {
        "exercise_name": "Curl",
        "rule_id": "CURL_SHOULDER_STABLE",
        "applies_to": {"phase": "curling"},
        "joint": "shoulder",
        "condition": "shoulder_stability >= 0.9",
        "message": "Gardez les coudes immobiles",
        "severity": "high"
    }
]

# Ajouter les règles
rule_ids = []
for rule in rules:
    rule_id = repo.create_rule(rule)
    rule_ids.append(rule_id)

# Associer les règles à l'exercice
repo.update_exercise(exercise_id, {"rule_ids": rule_ids})
print(f"Regles ajoutees : {len(rule_ids)}")
```

Exécuter :

```powershell
python scripts/mon_exercice.py
```

### Méthode 2 : Directement via MongoDB Compass

1. Ouvrir MongoDB Compass → Connexion à votre cluster
2. Base `virtucoach_db` → Collection `exercises`
3. **Insert Document** → Coller votre configuration JSON
4. Collection `rules` → **Insert Documents** → Ajouter vos règles
5. Mettre à jour l'exercice avec les `rule_ids`

### Champs importants

#### `phase_detection`

- **`detection_joint`** : Joint utilisé (`knee`, `elbow`, `hip`, `shoulder`)
- **`stand_threshold`** : Angle position haute (ex: 140° pour squat debout)
- **`bottom_threshold`** : Angle position basse (ex: 100° pour squat bas)

#### `phases`

Définir les phases de votre exercice :

- Phases standards : `stand`, `down`, `bottom`, `up`, `plank`
- Vous pouvez créer vos propres noms de phases

#### Règles - `condition`

Syntaxe des conditions (features disponibles) :

- `knee_angle_avg <= 100` - Angle moyen des genoux
- `hip_angle_avg >= 60` - Angle moyen des hanches
- `spine_angle >= 140` - Angle du dos
- `neck_angle >= 155 and neck_angle <= 180` - Cou aligné
- `heel_lift <= 30` - Talons au sol

### Exemples d'exercices

| Exercice | Joint | Stand | Bottom | Phases                                  |
| -------- | ----- | ----- | ------ | --------------------------------------- |
| Squat    | knee  | 140°  | 100°   | stand, down, bottom, up                 |
| Pompe    | elbow | 140°  | 90°    | plank, down, bottom, up                 |
| Planche  | hip   | 170°  | 150°   | plank (statique)                        |
| Curl     | elbow | 160°  | 70°    | extended, curling, contracted, lowering |

## 📁 Structure du projet

```
virtucoach/
│
├── infrastructure/              # Composants techniques
│   ├── camera/
│   │   └── camera_stream.py    # Capture vidéo temps réel
│   ├── pose/
│   │   ├── pose_selector.py    # Sélection du modèle
│   │   ├── mediapipe_pose.py   # Détection MediaPipe (EMA smoothing)
│   │   └── movenet_pose.py     # Détection MoveNet
│   └── database/
│       ├── mongo_config.py     # Configuration MongoDB
│       ├── mongo_client.py     # Client singleton
│       └── exercise_repository.py # Repository pattern
│
├── core/                        # Logique métier
│   ├── evaluation_engine.py    # Moteur d'évaluation principal
│   ├── rep_counter.py          # Compteur de répétitions (correct/incorrect)
│   ├── feature_extractor.py    # Extraction angles/distances
│   ├── phase_detector.py       # Détection de phase générique
│   └── rule_engine.py          # Évaluation des règles
│
├── services/                    # Services utilisateur
│   ├── feedback_manager.py     # Feedback visuel + audio (gTTS + pygame)
│   └── ui/
│       └── exercise_menu.py    # Menu graphique interactif
│
├── utils/
│   └── geometry.py             # Fonctions géométriques
│
├── config/
│   └── squat.json              # Configuration legacy (critères pose)
│
├── scripts/
│   ├── migrate_all_exercises.py      # Migration JSON → MongoDB
│   ├── test_mongodb_connection.py    # Test de connexion
│   └── setup_atlas.py                # Assistant configuration MongoDB
│
├── models/
│   └── pose_landmarker_heavy.task    # Modèle MediaPipe
│
├── main.py                      # Point d'entrée principal
├── requirements.txt             # Dépendances Python
├── .env                         # Configuration (à créer)
├── .env.example                 # Template de configuration
└── README.md                    # Ce fichier
```

## 🔧 Détails techniques

### Modèles de pose disponibles

#### MediaPipe (Recommandé)

- **Précision** : Haute (33 keypoints)
- **Vitesse** : 25-30 FPS
- **Particularité** : EMA smoothing (alpha=0.5) pour stabilité
- **Usage** : Exercices nécessitant haute précision

#### MoveNet

- **Précision** : Moyenne (17 keypoints)
- **Vitesse** : 30-60 FPS
- **Usage** : Exercices rapides, performance prioritaire

### Système d'évaluation

#### Évaluation binaire

- **Logique** : ANY rule violation = INCORRECT
- **Pas de score** : Seulement correct/incorrect
- **RepCounter** : Retourne tuple `(rep_completed: bool, rep_was_correct: bool)`

#### Phases détectées automatiquement

```python
# Détection basée sur l'angle d'un joint
angle >= stand_threshold  → Phase initiale (stand/plank)
angle <= bottom_threshold → Phase basse (bottom)
Intermédiaire descendant  → Phase down
Intermédiaire montant     → Phase up
```

### Système de feedback

#### Feedback visuel

- Squelette coloré en temps réel
- Vert : Répétition correcte
- Rouge : Erreur détectée
- Messages d'erreur par phase

#### Feedback audio (gTTS + pygame)

- TTS en français
- Messages : "Repetition X, correcte/incorrecte"
- Anti-spam : 3 secondes entre messages identiques
- Thread non-bloquant

### EMA Smoothing (MediaPipe)

```python
# Formule : smooth = alpha * previous + (1-alpha) * current
# alpha = 0.5 → 50% previous + 50% current
# Réduit les vibrations du squelette tout en gardant réactivité
```

### MongoDB Atlas (Cloud)

- **Plan gratuit** : M0 (512MB)
- **Collections** : exercises, rules
- **Connexion** : URI dans .env
- **Repository pattern** : Abstraction des requêtes

## 🧪 Tests et debugging

### Tester les modules individuellement

```powershell
# Test caméra
python infrastructure/camera/camera_stream.py

# Test pose estimation
python infrastructure/pose/mediapipe_pose.py

# Test connexion MongoDB
python scripts/test_mongodb_connection.py

# Test rule engine
python core/rule_engine.py

# Test feedback
python services/feedback_manager.py
```

### Vérifier l'état de la base

```powershell
# Lister tous les exercices
python main.py --list

# Affiche :
# - Nom de chaque exercice
# - Famille (Upper Body, Lower Body, Core)
# - Type de mouvement
# - Nombre de phases
# - Exercice par défaut marqué
```

### Visualiser dans MongoDB Compass

1. Télécharger MongoDB Compass : https://www.mongodb.com/try/download/compass
2. Connexion avec votre URI MongoDB Atlas
3. Base : `virtucoach_db`
4. Collections : `exercises` (7 exercices), `rules` (règles associées)

### Requêtes MongoDB utiles

```javascript
// Se connecter (mongosh)
mongosh "mongodb+srv://cluster0.xxxxx.mongodb.net/" --username virtucoach_user

// Utiliser la base
use virtucoach_db

// Compter les documents
db.exercises.countDocuments()
db.rules.countDocuments()

// Voir tous les exercices
db.exercises.find().pretty()

// Voir les règles d'une phase
db.rules.find({"applies_to.phase": "bottom"}).pretty()

// Voir les règles critiques
db.rules.find({"severity": "high"}).pretty()
```

## 🐛 Dépannage

### Erreur : "ServerSelectionTimeoutError"

**Cause** : Impossible de se connecter à MongoDB Atlas

**Solutions** :

1. ✅ Vérifier votre connexion Internet
2. ✅ Vérifier l'URI dans `.env` (pas de `<password>`)
3. ✅ Vérifier que votre IP est autorisée (0.0.0.0/0 dans Network Access)
4. ✅ Encoder les caractères spéciaux du mot de passe

### Erreur : "Authentication failed"

**Cause** : Username ou password incorrect

**Solutions** :

1. ✅ Vérifier username/password dans `.env`
2. ✅ Vérifier que l'utilisateur existe (Database Access dans MongoDB Atlas)
3. ✅ Encoder les caractères spéciaux : @ → %40, % → %25

### Erreur : "Exercice non trouvé"

**Cause** : Base de données vide

**Solution** :

```powershell
python scripts/migrate_all_exercises.py
```

### Erreur : "ModuleNotFoundError: pymongo"

**Cause** : Dépendances non installées

**Solution** :

```powershell
pip install -r requirements.txt
```

### La caméra ne démarre pas

**Solutions** :

1. ✅ Vérifier que la webcam est connectée
2. ✅ Tester avec un autre logiciel (VLC, Camera app)
3. ✅ Changer `camera_id` dans le code (essayer 0, 1, 2)
4. ✅ Fermer les applications utilisant la caméra

### Performance lente (< 15 FPS)

**Solutions** :

1. ✅ Réduire la résolution (640x480 → 320x240)
2. ✅ Utiliser MoveNet au lieu de MediaPipe
3. ✅ Fermer les applications gourmandes
4. ✅ Désactiver le smoothing EMA

### Squelette vibrant

**Cause** : Smoothing EMA trop faible

**Solution** : Augmenter `smoothing_factor` dans `mediapipe_pose.py` (actuellement 0.5, essayer 0.6-0.7)

### Audio ne fonctionne pas

**Vérifications** :

1. ✅ `feedback.audio_enabled = true` dans MongoDB
2. ✅ `gTTS` et `pygame` installés
3. ✅ Volume système activé
4. ✅ Vérifier les logs dans le terminal (messages de debug)

### Réinitialiser la base de données

```python
from infrastructure.database.mongo_client import get_db_client

client = get_db_client()
db = client.get_database()

# Supprimer toutes les données
db.exercises.delete_many({})
db.rules.delete_many({})

print("Base reinitialisee")
```

Puis relancer :

```powershell
python scripts/migrate_all_exercises.py
```

## 📈 Performance et optimisations

### Métriques cibles

- **FPS** : 25-30 FPS (MediaPipe), 30-60 FPS (MoveNet)
- **Latence** : < 100ms (détection → feedback)
- **RAM** : ~500MB (MediaPipe), ~300MB (MoveNet)

### Optimisations implémentées

- ✅ EMA smoothing (alpha=0.5) pour stabilité du squelette
- ✅ Évaluation par phase (pas de réévaluation excessive)
- ✅ Cache des règles MongoDB (chargement une fois)
- ✅ Audio thread non-bloquant
- ✅ Repository pattern pour requêtes optimisées

### Optimisations futures possibles

- [ ] GPU acceleration (CUDA)
- [ ] Batch processing des frames
- [ ] Downsampling intelligent (skip frames)
- [ ] Modèle de pose optimisé (TensorFlow Lite)

## 🎓 Architecture Clean Code

### Principes appliqués

**Separation of Concerns**

- `infrastructure/` : Composants techniques (camera, pose, database)
- `core/` : Logique métier (évaluation, comptage)
- `services/` : Services utilisateur (feedback, UI)

**Repository Pattern**

- Abstraction des requêtes MongoDB
- Testable facilement (mock repository)
- Changement de DB sans toucher au code métier

**Dependency Injection**

- Composants découplés
- Configuration externe (MongoDB)
- Testable unitairement

**Single Responsibility**

- Chaque classe = 1 responsabilité
- `RepCounter` : Compter répétitions
- `RuleEngine` : Évaluer règles
- `FeedbackManager` : Gérer feedback

## 📊 Évolution du projet

### Version 1.0 - Prototype Squat (Ancien)

- ❌ Code hardcodé pour Squat uniquement
- ❌ Règles dans JSON statiques
- ❌ Aucune détection de phase
- ❌ Système de score complexe

### Version 2.0 - Générique MongoDB (Actuel)

- ✅ Architecture 100% générique
- ✅ Configuration MongoDB dynamique
- ✅ Support multi-exercices
- ✅ Détection de phase automatique
- ✅ Évaluation binaire (correct/incorrect)
- ✅ Menu graphique interactif
- ✅ Audio feedback
- ✅ EMA smoothing

### Futures améliorations possibles

- [ ] Machine Learning (CNN pour posture)
- [ ] Multi-personnes (tracking simultané)
- [ ] Historique de progression (base de données utilisateurs)
- [ ] Interface web (React/Vue.js)
- [ ] API REST (FastAPI)
- [ ] Export vidéo annoté
- [ ] Mobile app (React Native)
- [ ] Comparaison avec expert (overlay vidéo)

## 🤝 Contribution

### Pour ajouter un exercice

1. Créer un script Python avec la configuration
2. Définir les phases et règles
3. Exécuter le script pour l'ajouter à MongoDB
4. Tester avec `python main.py`

### Pour modifier le code

1. Fork le projet
2. Créer une branche (`git checkout -b feature/ma-fonctionnalite`)
3. Commit (`git commit -m "Ajout de ma fonctionnalité"`)
4. Push (`git push origin feature/ma-fonctionnalite`)
5. Ouvrir une Pull Request

### Guidelines de code

- PEP 8 (formatting Python)
- Docstrings pour les fonctions publiques
- Type hints pour paramètres et retours
- Tests unitaires pour nouvelle logique métier

## 📄 Licence

Ce projet est un prototype éducatif.

## 🙏 Remerciements

### Technologies utilisées

- **MediaPipe** (Google) - Detection de pose haute précisionision
- **OpenCV** - Traitement d'images et vidéo
- **MongoDB Atlas** - Base de données cloud
- **gTTS** - Text-to-Speech en français
- **pygame** - Lecture audio
- **NumPy** - Calculs numériques

### Inspiration

- Recherches en biomécanique sportive
- Systèmes de coaching virtuels existants
- Feedback de coaches sportifs professionnels

---

**Version** : 2.0 (Architecture Générique)  
**Dernière mise à jour** : Février 2026  
**Statut** : Production-ready pour prototypage

Pour toute question : GitHub Issues ou contact@virtucoach.com
