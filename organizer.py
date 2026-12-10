import argparse
import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path
import requests
from pypdf import PdfReader

OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"
OLLAMA_GENERATE_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "qwen3:4b"
DEFAULT_OCR_LANG = "fra+eng"
MIN_TEXT_LENGTH_FOR_OCR = 30
HISTORY_FILENAME = ".organizer_history.json"

CATEGORIES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
    "Documents": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx", ".csv"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov"],
    "Audio": [".mp3", ".wav", ".flac", ".ogg"],
    "Installateurs": [".exe", ".msi", ".deb", ".iso"],
}

AI_SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
SYSTEM_FILES = {"ntuser.dat", "desktop.ini", "thumbs.db"}
PROTECTED_EXTENSIONS = {".dat", ".log", ".ini", ".sys", ".tmp"}
PROJECT_FILES = {
    "organizer.py",
    "requirements.txt",
    "README.md",
    ".gitignore",
    "pytest.ini",
    HISTORY_FILENAME,
}


def normalize_path(raw_path):
    """Convertit un chemin Windows (ex: C:\\Users\\...) en chemin WSL2 si nécessaire."""
    cleaned = raw_path.strip().strip('"').strip("'")
    if len(cleaned) >= 2 and cleaned[1] == ":":
        drive_letter = cleaned[0].lower()
        rest_of_path = cleaned[2:].replace("\\", "/")
        return f"/mnt/{drive_letter}{rest_of_path}"
    return cleaned


def extract_pdf_text_ocr(pdf_path, max_chars=1200, max_pages=2, ocr_lang=DEFAULT_OCR_LANG):
    """Fallback OCR léger pour les PDF scannés (pypdfium2 + Tesseract)."""
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError:
        print("  [Info] OCR indisponible (installez pypdfium2 et pytesseract).")
        return ""

    pdf = None
    try:
        pdf = pdfium.PdfDocument(str(pdf_path))
        text_parts = []
        total_len = 0

        for page_index in range(min(len(pdf), max_pages)):
            page = pdf[page_index]
            bitmap = page.render(scale=2)
            pil_image = bitmap.to_pil()
            try:
                page_text = pytesseract.image_to_string(pil_image, lang=ocr_lang)
            except pytesseract.TesseractError:
                page_text = pytesseract.image_to_string(pil_image)
            finally:
                pil_image.close()

            cleaned_page = page_text.strip()
            if cleaned_page:
                text_parts.append(cleaned_page)
                total_len += len(cleaned_page) + 1
                if total_len >= max_chars:
                    break

        return "\n".join(text_parts)[:max_chars].strip()
    except pytesseract.TesseractNotFoundError:
        print("  [Info] Tesseract introuvable (sudo apt install tesseract-ocr tesseract-ocr-fra).")
        return ""
    except Exception as e:
        print(f"  [Info] Échec OCR sur {pdf_path.name} ({e})")
        return ""
    finally:
        if pdf is not None:
            pdf.close()


def extract_pdf_text(pdf_path, max_chars=1200, enable_ocr=True, ocr_lang=DEFAULT_OCR_LANG):
    """Extrait le début du texte d'un PDF (2 premières pages max), avec fallback OCR si scanné."""
    text = ""
    try:
        reader = PdfReader(str(pdf_path))
        for page in reader.pages[:2]:
            text += (page.extract_text() or "") + "\n"
            if len(text) >= max_chars:
                break
        text = text[:max_chars].strip()
    except Exception as e:
        print(f"  [Info] Impossible de lire le texte de {pdf_path.name} ({e})")

    if len(text) < MIN_TEXT_LENGTH_FOR_OCR and enable_ocr:
        print(f"  [OCR] Peu ou pas de texte natif dans {pdf_path.name}, tentative OCR...")
        ocr_text = extract_pdf_text_ocr(pdf_path, max_chars=max_chars, ocr_lang=ocr_lang)
        if ocr_text:
            return ocr_text

    return text


def extract_docx_text(docx_path, max_chars=1200):
    """Extrait le début du texte d'un document Word (.docx), paragraphes et tableaux inclus."""
    try:
        from docx import Document
    except ImportError:
        print("  [Info] Module 'python-docx' absent (pip install python-docx).")
        return ""

    try:
        doc = Document(str(docx_path))
        chunks = []
        total_len = 0

        for para in doc.paragraphs:
            line = para.text.strip()
            if line:
                chunks.append(line)
                total_len += len(line) + 1
                if total_len >= max_chars:
                    break

        if total_len < max_chars:
            for table in doc.tables:
                for row in table.rows:
                    row_text = " ".join(
                        cell.text.strip() for cell in row.cells if cell.text.strip()
                    )
                    if row_text:
                        chunks.append(row_text)
                        total_len += len(row_text) + 1
                        if total_len >= max_chars:
                            break
                if total_len >= max_chars:
                    break

        return "\n".join(chunks)[:max_chars].strip()
    except Exception as e:
        print(f"  [Info] Impossible de lire le texte de {docx_path.name} ({e})")
        return ""


def extract_document_text(file_path, max_chars=1200, enable_ocr=True, ocr_lang=DEFAULT_OCR_LANG):
    """Route l'extraction de texte selon l'extension (.pdf ou .docx)."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return extract_pdf_text(
            file_path, max_chars=max_chars, enable_ocr=enable_ocr, ocr_lang=ocr_lang
        )
    if ext == ".docx":
        return extract_docx_text(file_path, max_chars=max_chars)
    return ""


def clean_filename_stem(raw_name):
    """Nettoie la réponse du LLM pour obtenir un nom de fichier ASCII valide."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_name, flags=re.DOTALL).strip()
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    cleaned = lines[0] if lines else ""

    cleaned = re.sub(r"\.(pdf|docx)$", "", cleaned, flags=re.IGNORECASE)
    cleaned = unicodedata.normalize("NFKD", cleaned).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", cleaned.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")

    return cleaned[:50].rstrip("_")


def generate_smart_name(text, original_stem, model_name=DEFAULT_MODEL):
    """Demande à Ollama un nom de fichier court en JSON structuré."""
    if not text:
        print("  [Info] Aucun texte extractible. Nom original conservé.")
        return original_stem

    payload = {
        "model": model_name,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Tu es un outil de renommage de fichiers. "
                    "Réponds UNIQUEMENT avec un objet JSON contenant la clé 'filename'. "
                    "La valeur doit être un titre court en français décrivant le sujet du document : "
                    "3 à 5 mots en minuscules, séparés par des underscores _, sans accents ni extension. "
                    "Exemples : cours_intelligence_artificielle, evaluation_mathematiques, rapport_stage_reseaux. "
                    "/no_think"
                ),
            },
            {
                "role": "user",
                "content": f"Extrait du document :\n{text}\n\nGénère le nom de fichier en JSON. /no_think",
            },
        ],
        "stream": False,
        "think": False,
        "format": {
            "type": "object",
            "properties": {"filename": {"type": "string"}},
            "required": ["filename"],
        },
        "options": {
            "num_predict": 45,
            "temperature": 0.1,
        },
    }

    try:
        response = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=120)
        response.raise_for_status()
        content = response.json().get("message", {}).get("content", "").strip()

        try:
            raw_name = json.loads(content).get("filename", "")
        except json.JSONDecodeError:
            raw_name = content

        clean_name = clean_filename_stem(raw_name)

        if len(clean_name) >= 3:
            return clean_name

        print(f"  [Info] Réponse IA ignorée ('{content[:60]}'). Nom original conservé.")
    except requests.exceptions.ConnectionError:
        print("  [Attention] Ollama n'est pas joignable sur localhost:11434. Nom original conservé.")
    except Exception as e:
        print(f"  [Attention] Erreur IA ({e}). Nom original conservé.")

    return original_stem


def unload_model(model_name=DEFAULT_MODEL):
    """Décharge le modèle de la VRAM à la fin du tri pour reposer le GPU."""
    try:
        requests.post(
            OLLAMA_GENERATE_URL,
            json={"model": model_name, "keep_alive": 0},
            timeout=10,
        )
    except Exception:
        pass


def get_unique_destination(dest_dir, filename, reserved_paths=None):
    """Garantit un nom unique (y compris pendant une simulation --dry-run)."""
    reserved = reserved_paths if reserved_paths is not None else set()
    dest_path = dest_dir / filename
    counter = 1
    stem = Path(filename).stem
    suffix = Path(filename).suffix

    while dest_path.exists() or dest_path in reserved:
        dest_path = dest_dir / f"{stem}_{counter}{suffix}"
        counter += 1

    reserved.add(dest_path)
    return dest_path


def load_history(target_path):
    """Charge la liste des sessions enregistrées dans le dossier cible."""
    history_file = target_path / HISTORY_FILENAME
    if not history_file.exists():
        return []
    try:
        data = json.loads(history_file.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_history_session(target_path, moves):
    """Ajoute une session de déplacements au journal JSON du dossier cible."""
    if not moves:
        return
    sessions = load_history(target_path)
    sessions.append(
        {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "moves": moves,
        }
    )
    history_file = target_path / HISTORY_FILENAME
    history_file.write_text(
        json.dumps(sessions, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def undo_last_organize(target_dir, dry_run=False):
    """Annule la dernière session de tri et restaure les fichiers à leur emplacement d'origine."""
    target_path = Path(normalize_path(target_dir)).expanduser()

    if not target_path.exists() or not target_path.is_dir():
        print(f"Erreur : Le dossier '{target_path}' n'existe pas.")
        return

    sessions = load_history(target_path)
    if not sessions:
        print(f"Aucun historique de tri à annuler dans '{target_path}'.")
        return

    last_session = sessions.pop()
    moves = last_session.get("moves", [])
    timestamp = last_session.get("timestamp", "inconnue")

    if dry_run:
        print(f"=== SIMULATION D'ANNULATION (--undo --dry-run) sur {target_path} ===")
        print(f"Session ciblée : {timestamp} ({len(moves)} opération(s))\n")
    else:
        print(f"Annulation du tri du {timestamp} sur {target_path}...")

    restored_count = 0
    candidate_dirs = set()

    for move in reversed(moves):
        src_path = Path(move["src"])
        dst_path = Path(move["dst"])

        if not dst_path.exists():
            print(f"  [Ignoré] Fichier déplacé introuvable : {dst_path.name}")
            continue

        restored_target = (
            get_unique_destination(src_path.parent, src_path.name)
            if src_path.exists()
            else src_path
        )

        rel_dst = (
            dst_path.relative_to(target_path)
            if dst_path.is_relative_to(target_path)
            else dst_path.name
        )

        if dry_run:
            print(f"[Simulation] {rel_dst} -> {restored_target.name}")
            restored_count += 1
        else:
            try:
                restored_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst_path), str(restored_target))
                print(f"Restauré : {rel_dst} -> {restored_target.name}")
                restored_count += 1
                if dst_path.parent != target_path:
                    candidate_dirs.add(dst_path.parent)
            except Exception as e:
                print(f"  [Erreur] Impossible de restaurer {dst_path.name} : {e}")

    if not dry_run:
        for folder in sorted(candidate_dirs, key=lambda p: len(p.parts), reverse=True):
            try:
                if folder.exists() and folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                pass

        history_file = target_path / HISTORY_FILENAME
        if sessions:
            history_file.write_text(
                json.dumps(sessions, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        elif history_file.exists():
            history_file.unlink()

    action = "simulé(s)" if dry_run else "restauré(s)"
    print(f"\nTerminé ! {restored_count} fichier(s) {action}.")


def organize_folder(
    target_dir,
    dry_run=False,
    model_name=DEFAULT_MODEL,
    use_ai=True,
    enable_ocr=True,
    ocr_lang=DEFAULT_OCR_LANG,
):
    target_path = Path(normalize_path(target_dir)).expanduser()

    if not target_path.exists() or not target_path.is_dir():
        print(f"Erreur : Le dossier '{target_path}' n'existe pas.")
        return

    if target_path.parent == Path("/mnt/c/Users"):
        print("Sécurité : Impossible de trier la racine du dossier utilisateur Windows.")
        print("Veuillez cibler un sous-dossier précis (ex: C:\\Users\\kouss\\Downloads).")
        return

    if dry_run:
        print(f"=== MODE SIMULATION (--dry-run) sur {target_path} ===")
        print("Aucun fichier ne sera déplacé ni renommé.\n")

    files_processed = 0
    ai_used = False
    reserved_paths = set()
    recorded_moves = []

    try:
        for item in sorted(target_path.iterdir()):
            if (
                item.is_dir()
                or item.name.startswith(".")
                or item.name.lower() in SYSTEM_FILES
                or item.suffix.lower() in PROTECTED_EXTENSIONS
                or item.name in PROJECT_FILES
            ):
                continue

            file_ext = item.suffix.lower()
            destination_folder = "Autres"

            for category, extensions in CATEGORIES.items():
                if file_ext in extensions:
                    destination_folder = category
                    break

            new_filename = item.name

            if file_ext in AI_SUPPORTED_EXTENSIONS and use_ai:
                print(f"Analyse IA en cours pour : {item.name}...")
                ai_used = True
                text = extract_document_text(
                    item, enable_ocr=enable_ocr, ocr_lang=ocr_lang
                )
                smart_stem = generate_smart_name(text, item.stem, model_name=model_name)
                new_filename = f"{smart_stem}{file_ext}"

            dest_dir_path = target_path / destination_folder
            final_dest = get_unique_destination(dest_dir_path, new_filename, reserved_paths)

            if dry_run:
                print(f"[Simulation] {item.name} -> {destination_folder}/{final_dest.name}")
                files_processed += 1
            else:
                dest_dir_path.mkdir(exist_ok=True)
                try:
                    shutil.move(str(item), str(final_dest))
                    print(f"Déplacé : {item.name} -> {destination_folder}/{final_dest.name}")
                    files_processed += 1
                    recorded_moves.append({"src": str(item), "dst": str(final_dest)})
                except PermissionError:
                    print(f"  [Ignoré] Fichier verrouillé ou protégé : {item.name}")
                except Exception as e:
                    print(f"  [Erreur] Impossible de déplacer {item.name} : {e}")
    except KeyboardInterrupt:
        print("\nTri interrompu par l'utilisateur.")
    finally:
        if ai_used:
            unload_model(model_name)
        if not dry_run and recorded_moves:
            save_history_session(target_path, recorded_moves)

    action = "simulé(s)" if dry_run else "organisé(s)"
    print(f"\nTerminé ! {files_processed} fichier(s) {action}.")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Trie un dossier par catégories et renomme les PDF/DOCX via Ollama en local."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        help="Chemin du dossier à trier (format Linux/WSL2 ou Windows C:\\...)",
    )
    parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Prévisualise les opérations sans modifier les fichiers.",
    )
    parser.add_argument(
        "--undo",
        action="store_true",
        help="Annule le dernier tri effectué dans ce dossier et restaure les fichiers d'origine.",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Modèle Ollama à utiliser (défaut : {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Trie uniquement par extension sans appeler Ollama.",
    )
    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Désactive le fallback OCR sur les PDF scannés.",
    )
    parser.add_argument(
        "--ocr-lang",
        default=DEFAULT_OCR_LANG,
        help=f"Langues Tesseract séparées par '+' (ex: fra+eng+ara, défaut : {DEFAULT_OCR_LANG}).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    dossier = args.folder or input(
        "Entrez le chemin du dossier à trier (ex: C:\\Users\\kouss\\Downloads) : "
    )
    if args.undo:
        undo_last_organize(dossier, dry_run=args.dry_run)
    else:
        organize_folder(
            dossier,
            dry_run=args.dry_run,
            model_name=args.model,
            use_ai=not args.no_ai,
            enable_ocr=not args.no_ocr,
            ocr_lang=args.ocr_lang,
        )
