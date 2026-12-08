# Smart File Organizer (Local LLM + GPU)

Outil Python en ligne de commande permettant de **trier automatiquement** un dossier par catégories et de **renommer intelligemment les fichiers PDF** d'après leur contenu réel, grâce à un modèle de langage 100 % local (**Ollama** + `qwen3:4b`) accéléré sur GPU NVIDIA.

Aucune donnée ne quitte la machine.

## Fonctionnalités

- **Tri automatique par extension** : classe les fichiers dans `Documents`, `Images`, `Archives`, `Videos`, `Audio`, `Installateurs` et `Autres`.
- **Renommage sémantique multilingue des PDF** : extrait le texte des 2 premières pages (`pypdf`) et génère un nom de fichier court, propre et normalisé en ASCII via l'API *Structured Outputs* (JSON Schema) d'Ollama.
- **Mode simulation (`--dry-run`)** : prévisualise tous les déplacements et renommages sans modifier le disque.
- **Gestion thermique et mémoire GPU** : limite la génération (`num_predict`) et décharge automatiquement le modèle de la VRAM (`keep_alive: 0`) à la fin de l'exécution ou en cas d'interruption (`Ctrl+C`).
- **Sécurité et compatibilité WSL2 / Windows** : convertit automatiquement les chemins Windows (`C:\Users\...`) vers `/mnt/c/...`, ignore les fichiers système et bloque le tri accidentel de la racine utilisateur.

## Prérequis

- Python 3.10+
- [Ollama](https://ollama.com/) installé en local
- Modèle `qwen3:4b` (testé sur **NVIDIA RTX 2060 6 Go VRAM** sous Windows + WSL2 Ubuntu)

## Installation

```bash
git clone [https://github.com/](https://github.com/)<votre-utilisateur>/smart-file-organizer.git
cd smart-file-organizer

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

ollama pull qwen3:4b
```

### Démarrer Ollama sur GPU NVIDIA sous WSL2

Si Ollama bascule par défaut sur le CPU dans WSL2 malgré un pilote NVIDIA Windows récent, forcez la bibliothèque CUDA WSL2 et désactivez le sondage Vulkan :

```bash
OLLAMA_VULKAN=0 OLLAMA_LLM_LIBRARY=cuda_v13 LD_LIBRARY_PATH=/usr/lib/wsl/lib /usr/local/bin/ollama serve > /tmp/ollama.log 2>&1 &
```

Vérifiez l'accélération matérielle avec `ollama ps` (`100% GPU`).

## Utilisation

```bash
# Prévisualiser le tri sans modifier aucun fichier (recommandé)
python3 organizer.py /chemin/vers/dossier --dry-run

# Lancer le tri et le renommage IA
python3 organizer.py /chemin/vers/dossier

# Utiliser un chemin Windows directement depuis WSL2
python3 organizer.py "C:\Users\kouss\Downloads" --dry-run

# Changer de modèle Ollama ou trier sans IA
python3 organizer.py /chemin/vers/dossier --model qwen3:4b
python3 organizer.py /chemin/vers/dossier --no-ai
```

Sans argument, le script demande le chemin du dossier de manière interactive.

## Exemple de renommage IA (PDF réels)

| Fichier d'origine | Résultat après analyse du contenu (`qwen3:4b`) |
|---|---|
| `01- Intro IA.pdf` | `Documents/introduction_recherche_connaissance.pdf` |
| `algorithms_with_predictions fr-FR.pdf` | `Documents/algorithmes_predictions.pdf` |
| `2تقييم_الرياضيات_الجديد.pdf` | `Documents/exercice_mathematiques.pdf` |
| `01_RadixSpline_fr.pdf` | `Documents/index_appris_radixspline.pdf` |
| `2016-2017-ENIT-IA-TD-1.pdf` | `Documents/td_representation_problemes.pdf` |
