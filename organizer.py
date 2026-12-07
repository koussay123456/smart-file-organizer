import os
import shutil
from pathlib import Path

CATEGORIES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
    "Documents": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx", ".csv"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov"],
    "Audio": [".mp3", ".wav", ".flac", ".ogg"],
    "Installateurs": [".exe", ".msi", ".deb", ".iso"]
}

def normalize_path(raw_path):
    # Supprimer les guillemets éventuels si le chemin a été copié depuis Windows
    cleaned = raw_path.strip().strip('"').strip("'")
    # Convertir un chemin Windows (ex: C:\Users\...) en chemin WSL (/mnt/c/Users/...)
    if len(cleaned) >= 2 and cleaned[1] == ":":
        drive_letter = cleaned[0].lower()
        rest_of_path = cleaned[2:].replace("\\", "/")
        return f"/mnt/{drive_letter}{rest_of_path}"
    return cleaned

def organize_folder(target_dir):
    target_path = Path(normalize_path(target_dir))

    if not target_path.exists():
        print(f"Erreur : Le dossier '{target_path}' n'existe pas.")
        return

    files_moved = 0

    for item in target_path.iterdir():
        if item.is_dir() or item.name == "organizer.py":
            continue

        file_ext = item.suffix.lower()
        destination_folder = "Autres"

        for category, extensions in CATEGORIES.items():
            if file_ext in extensions:
                destination_folder = category
                break

        dest_dir_path = target_path / destination_folder
        dest_dir_path.mkdir(exist_ok=True)

        shutil.move(str(item), str(dest_dir_path / item.name))
        print(f"Déplacé : {item.name} -> {destination_folder}/")
        files_moved += 1

    print(f"\nTerminé ! {files_moved} fichier(s) organisé(s).")

if __name__ == "__main__":
    dossier = input("Entrez le chemin du dossier à trier : ")
    organize_folder(dossier)
