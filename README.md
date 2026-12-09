# Smart File Organizer (Local LLM + GPU)

[![Tests unitaires](https://github.com/<votre-utilisateur>/smart-file-organizer/actions/workflows/tests.yml/badge.svg)](https://github.com/<votre-utilisateur>/smart-file-organizer/actions/workflows/tests.yml)

Outil Python en ligne de commande permettant de **trier automatiquement** un dossier par catégories et de **renommer intelligemment les documents PDF et Word (`.docx`)** d'après leur contenu réel, grâce à un modèle de langage 100 % local (**Ollama** + `qwen3:4b`) accéléré sur GPU NVIDIA.

Aucune donnée ne quitte la machine.

## Fonctionnalités

- **Tri automatique par extension** : classe les fichiers dans `Documents`, `Images`, `Archives`, `Videos`, `Audio`, `Installateurs` et `Autres`.
- **Renommage sémantique multilingue (PDF et Word)** :
  - **PDF natifs** : extrait le texte des 2 premières pages via `pypdf`.
  - **PDF scannés (repli OCR)** : bascule automatiquement sur `pypdfium2` + **Tesseract OCR** lorsqu'un PDF ne contient pas de texte sélectionnable (désactivable via `--no-ocr`, langues configurables via `--ocr-lang`).
  - **Documents Word (`.docx`)** : extrait le texte des paragraphes et des tableaux via `python-docx`.
  - **Sortie structurée stricte** : génère un nom de fichier court, propre et normalisé en ASCII via l'API *Structured Outputs* (JSON Schema) d'Ollama.
- **Mode simulation (`--dry-run`)** : prévisualise tous les déplacements et renommages sans modifier le disque.
- **Gestion thermique et mémoire GPU** : plafonne la génération (`num_predict`) et décharge automatiquement le modèle de la VRAM (`keep_alive: 0`) à la fin du tri ou en cas d'interruption (`Ctrl+C`).
- **Sécurité et compatibilité WSL2 / Windows** : convertit automatiquement les chemins Windows (`C:\Users\...`) vers `/mnt/c/...`, ignore les fichiers système et bloque le tri accidentel de la racine utilisateur.

## Prérequis

- Python 3.10+
- [Ollama](https://ollama.com/) installé en local avec le modèle `qwen3:4b` (testé sur **NVIDIA RTX 2060 6 Go VRAM** sous Windows + WSL2 Ubuntu)
- **Tesseract OCR** (uniquement requis pour le repli OCR sur les PDF scannés)

## Installation

```bash
git clone [https://github.com/](https://github.com/)<votre-utilisateur>/smart-file-organizer.git
cd smart-file-organizer

# Dépendances système pour l'OCR (Ubuntu / WSL2)
sudo apt update && sudo apt install -y tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr-ara

# Environnement Python
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Téléchargement du modèle local
ollama pull qwen3:4b
