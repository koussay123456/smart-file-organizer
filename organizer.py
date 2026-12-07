import os
import re
import shutil
import requests
from pathlib import Path
from pypdf import PdfReader

# Configuration d'Ollama (tourne en local sur votre RTX 2060)
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "hf.co/unsloth/NVIDIA-Nemotron-3-Nano-4B-GGUF:Q4_K_M"

CATEGORIES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
    "Documents": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx", ".csv"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov"],
    "Audio": [".mp3", ".wav", ".flac", ".ogg"],
    "Installateurs": [".exe", ".msi", ".deb", ".iso"]
}

# Fichiers système à ne jamais déplacer
SYSTEM_FILES = {"ntuser.dat", "desktop.ini", "thumbs.db"}
PROTECTED_EXTENSIONS = {".dat", ".log", ".ini", ".sys", ".tmp"}

def normalize_path(raw_path):
    cleaned = raw_path.strip().strip('"').strip("'")
    if len(cleaned) >= 2 and cleaned[1] == ":":
        drive_letter = cleaned[0].lower()
        rest_of_path = cleaned[2:].replace("\\", "/")
        return f"/mnt/{drive_letter}{rest_of_path}"
    return cleaned

def extract_pdf_text(pdf_path, max_chars=1200):
    """Extrait le début du texte d'un PDF."""
    try:
        reader = PdfReader(str(pdf_path))
        text = ""
        for page in reader.pages[:2]:
            text += page.extract_text() or ""
            if len(text) >= max_chars:
                break
        return text[:max_chars].strip()
    except Exception as e:
        print(f"  [Info] Impossible de lire le texte de {pdf_path.name} ({e})")
        return ""

def generate_smart_name(text, original_stem):
    """Demande à Ollama (RTX 2060) de proposer un nom de fichier court et descriptif."""
    if not text:
        return original_stem

    prompt = (
        "Tu es un assistant de classement de fichiers. Lis cet extrait de document "
        "et génère UNIQUEMENT un nom de fichier court en français (3 à 5 mots maximum, "
        "en minuscules, séparés par des underscores _, sans accents ni extension). "
        "Exemple : facture_electricite_janvier ou cours_reseaux_tcp_ip. "
        "Ne réponds rien d'autre que le nom du fichier.\n\n"
        f"Texte du document :\n{text}"
    )

    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": MODEL_NAME, "prompt": prompt, "stream": False},
            timeout=30
        )
        response.raise_for_status()
        raw_name = response.json().get("response", "").strip()
        
        clean_name = re.sub(r'[^a-zA-Z0-9_-]', '_', raw_name.lower())
        clean_name = re.sub(r'_+', '_', clean_name).strip('_')
        
        if 3 <= len(clean_name) <= 50:
            return clean_name
    except requests.exceptions.ConnectionError:
        print("  [Attention] Ollama n'est pas joignable sur localhost:11434. Nom original conservé.")
    except Exception as e:
        print(f"  [Attention] Erreur IA ({e}). Nom original conservé.")

    return original_stem

def get_unique_destination(dest_dir, filename):
    dest_path = dest_dir / filename
    counter = 1
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    while dest_path.exists():
        dest_path = dest_dir / f"{stem}_{counter}{suffix}"
        counter += 1
    return dest_path

def organize_folder(target_dir):
    target_path = Path(normalize_path(target_dir))
    
    if not target_path.exists():
        print(f"Erreur : Le dossier '{target_path}' n'existe pas.")
        return

    # Sécurité : bloquer le tri de la racine du profil utilisateur Windows
    if target_path.parent == Path("/mnt/c/Users"):
        print("Sécurité : Impossible de trier la racine du dossier utilisateur Windows.")
        print("Veuillez cibler un sous-dossier précis (ex: C:\\Users\\kouss\\Downloads).")
        return

    files_moved = 0

    for item in target_path.iterdir():
        # Ignorer les dossiers, les fichiers du projet, les fichiers cachés (.) et les fichiers système
        if (
            item.is_dir()
            or item.name.startswith(".")
            or item.name.lower() in SYSTEM_FILES
            or item.suffix.lower() in PROTECTED_EXTENSIONS
            or item.name in ["organizer.py", "requirements.txt", "README.md"]
        ):
            continue

        file_ext = item.suffix.lower()
        destination_folder = "Autres"

        for category, extensions in CATEGORIES.items():
            if file_ext in extensions:
                destination_folder = category
                break

        new_filename = item.name

        if file_ext == ".pdf":
            print(f"Analyse IA en cours pour : {item.name}...")
            text = extract_pdf_text(item)
            smart_stem = generate_smart_name(text, item.stem)
            new_filename = f"{smart_stem}{file_ext}"

        dest_dir_path = target_path / destination_folder
        dest_dir_path.mkdir(exist_ok=True)

        final_dest = get_unique_destination(dest_dir_path, new_filename)
        
        try:
            shutil.move(str(item), str(final_dest))
            print(f"Déplacé : {item.name} -> {destination_folder}/{final_dest.name}")
            files_moved += 1
        except PermissionError:
            print(f"  [Ignoré] Fichier verrouillé ou protégé : {item.name}")
        except Exception as e:
            print(f"  [Erreur] Impossible de déplacer {item.name} : {e}")

    print(f"\nTerminé ! {files_moved} fichier(s) organisé(s).")

if __name__ == "__main__":
    dossier = input("Entrez le chemin du dossier à trier (ex: C:\\Users\\kouss\\Downloads) : ")
    organize_folder(dossier)
