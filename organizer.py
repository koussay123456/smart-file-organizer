import os
import shutil
from pathlib import Path

# Dictionnaire associant chaque catégorie aux extensions de fichiers correspondantes
CATEGORIES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
    "Documents": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx", ".csv"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov"],
    "Audio": [".mp3", ".wav", ".flac", ".ogg"],
    "Installateurs": [".exe", ".msi", ".deb", ".iso"]
}

def organize_folder(target_dir):
    target_path = Path(target_dir)
    
    if not target_path.exists():
        print(f"Erreur : Le dossier '{target_dir}' n'existe pas.")
        return

    files_moved = 0

    # Parcourir chaque élément dans le dossier cible
    for item in target_path.iterdir():
        # Ignorer les sous-dossiers et le script lui-même
        if item.is_dir() or item.name == "organizer.py":
            continue

        file_ext = item.suffix.lower()
        destination_folder = "Autres"

        # Trouver la bonne catégorie
        for category, extensions in CATEGORIES.items():
            if file_ext in extensions:
                destination_folder = category
                break

        # Créer le sous-dossier s'il n'existe pas encore
        dest_dir_path = target_path / destination_folder
        dest_dir_path.mkdir(exist_ok=True)

        # Déplacer le fichier
        shutil.move(str(item), str(dest_dir_path / item.name))
        print(f"Déplacé : {item.name} -> {destination_folder}/")
        files_moved += 1

    print(f"\nTerminé ! {files_moved} fichier(s) organisé(s).")

if __name__ == "__main__":
    # Demander à l'utilisateur quel dossier nettoyer (par défaut : un dossier de test)
    dossier = input("Entrez le chemin du dossier à trier (ex: ./test_zone) : ").strip()
    organize_folder(dossier)
