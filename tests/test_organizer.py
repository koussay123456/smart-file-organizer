import pytest
import requests
from docx import Document
import organizer


# --- Tests de normalize_path ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        (r"C:\Users\kouss\Downloads", "/mnt/c/Users/kouss/Downloads"),
        (r'  "D:\Projets\PDFs"  ', "/mnt/d/Projets/PDFs"),
        ("/home/koussay/test_sandbox", "/home/koussay/test_sandbox"),
        ("  '/home/koussay/docs'  ", "/home/koussay/docs"),
    ],
)
def test_normalize_path(raw, expected):
    assert organizer.normalize_path(raw) == expected


# --- Tests de clean_filename_stem ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Évaluation Mathématiques!.pdf", "evaluation_mathematiques"),
        ("Rapport de Stage Réseaux.DOCX", "rapport_de_stage_reseaux"),
        (
            "<think>réflexion interne\nsur deux lignes</think>\n  cours_ia_intro.PDF  \nLigne en trop",
            "cours_ia_intro",
        ),
        ("  algorithmes---avec___predictions  ", "algorithmes---avec_predictions"),
        ("تقييم_الرياضيات", ""),
    ],
)
def test_clean_filename_stem(raw, expected):
    assert organizer.clean_filename_stem(raw) == expected


def test_clean_filename_stem_truncates_to_50_chars():
    long_name = "mot_tres_long_" * 10
    result = organizer.clean_filename_stem(long_name)
    assert len(result) <= 50
    assert not result.endswith("_")


# --- Tests d'extraction DOCX et fallback OCR PDF ---

def test_extract_docx_text_reads_paragraphs_and_tables(tmp_path):
    docx_file = tmp_path / "rapport.docx"
    doc = Document()
    doc.add_paragraph("Rapport de projet Intelligence Artificielle")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Module"
    table.cell(0, 1).text = "Réseaux de neurones"
    doc.save(docx_file)

    extracted = organizer.extract_docx_text(docx_file)
    assert "Rapport de projet Intelligence Artificielle" in extracted
    assert "Module Réseaux de neurones" in extracted


def test_extract_pdf_text_triggers_ocr_when_scanned(tmp_path, monkeypatch):
    class DummyPage:
        def extract_text(self):
            return ""

    class DummyReader:
        def __init__(self, _path):
            self.pages = [DummyPage()]

    monkeypatch.setattr(organizer, "PdfReader", DummyReader)
    monkeypatch.setattr(
        organizer,
        "extract_pdf_text_ocr",
        lambda *args, **kwargs: "Facture electricite janvier 2026",
    )

    fake_pdf = tmp_path / "scan.pdf"
    assert organizer.extract_pdf_text(fake_pdf, enable_ocr=True) == "Facture electricite janvier 2026"
    assert organizer.extract_pdf_text(fake_pdf, enable_ocr=False) == ""


def test_extract_pdf_text_skips_ocr_when_native_text_is_sufficient(tmp_path, monkeypatch):
    class DummyPage:
        def extract_text(self):
            return "Introduction aux algorithmes avec predictions et structures de donnees."

    class DummyReader:
        def __init__(self, _path):
            self.pages = [DummyPage()]

    def fail_if_called(*args, **kwargs):
        raise AssertionError("L'OCR ne devrait pas être appelé quand le PDF contient déjà du texte.")

    monkeypatch.setattr(organizer, "PdfReader", DummyReader)
    monkeypatch.setattr(organizer, "extract_pdf_text_ocr", fail_if_called)

    result = organizer.extract_pdf_text(tmp_path / "natif.pdf", enable_ocr=True)
    assert "algorithmes avec predictions" in result


# --- Tests de get_unique_destination ---

def test_get_unique_destination_avoids_disk_and_reserved_collisions(tmp_path):
    (tmp_path / "rapport.pdf").write_text("existant")
    reserved = set()

    first = organizer.get_unique_destination(tmp_path, "rapport.pdf", reserved)
    second = organizer.get_unique_destination(tmp_path, "rapport.pdf", reserved)

    assert first.name == "rapport_1.pdf"
    assert second.name == "rapport_2.pdf"


# --- Tests de generate_smart_name (Ollama simulé) ---

def test_generate_smart_name_empty_text_returns_original():
    assert organizer.generate_smart_name("", "doc_scanne") == "doc_scanne"


def test_generate_smart_name_parses_structured_json(monkeypatch):
    class DummyResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": '{"filename": "Cours Réseaux TCP/IP.pdf"}'}}

    monkeypatch.setattr(organizer.requests, "post", lambda *args, **kwargs: DummyResponse())
    assert organizer.generate_smart_name("Extrait sur TCP/IP", "original") == "cours_reseaux_tcp_ip"


def test_generate_smart_name_connection_error_fallback(monkeypatch):
    def fake_post(*args, **kwargs):
        raise requests.exceptions.ConnectionError("serveur arrêté")

    monkeypatch.setattr(organizer.requests, "post", fake_post)
    assert organizer.generate_smart_name("Texte valide", "nom_initial") == "nom_initial"


# --- Tests du mode --dry-run et du tri complet ---

def test_organize_folder_dry_run_handles_pdf_and_docx(tmp_path, monkeypatch, capsys):
    (tmp_path / "photo.jpg").write_bytes(b"img")
    (tmp_path / "doc1.pdf").write_bytes(b"%PDF")
    (tmp_path / "doc2.pdf").write_bytes(b"%PDF")
    (tmp_path / "notes.docx").write_bytes(b"PK")
    (tmp_path / "desktop.ini").write_text("system")
    (tmp_path / ".env").write_text("hidden")

    unloaded = []
    monkeypatch.setattr(organizer, "extract_pdf_text", lambda *args, **kwargs: "Contenu PDF simulé")
    monkeypatch.setattr(organizer, "extract_docx_text", lambda *args, **kwargs: "Contenu Word simulé")
    monkeypatch.setattr(
        organizer,
        "generate_smart_name",
        lambda text, stem, model_name=None: "notes_word" if "Word" in text else "cours_ia",
    )
    monkeypatch.setattr(organizer, "unload_model", lambda model_name=None: unloaded.append(True))

    organizer.organize_folder(str(tmp_path), dry_run=True)

    assert (tmp_path / "photo.jpg").exists()
    assert (tmp_path / "doc1.pdf").exists()
    assert (tmp_path / "notes.docx").exists()
    assert not (tmp_path / "Images").exists()
    assert not (tmp_path / "Documents").exists()
    assert unloaded == [True]

    output = capsys.readouterr().out
    assert "[Simulation] photo.jpg -> Images/photo.jpg" in output
    assert "[Simulation] doc1.pdf -> Documents/cours_ia.pdf" in output
    assert "[Simulation] doc2.pdf -> Documents/cours_ia_1.pdf" in output
    assert "[Simulation] notes.docx -> Documents/notes_word.docx" in output
    assert "desktop.ini" not in output
    assert ".env" not in output


def test_organize_folder_no_ai_moves_files_and_skips_protected(tmp_path, monkeypatch):
    (tmp_path / "archive.zip").write_bytes(b"zip")
    (tmp_path / "cours.pdf").write_bytes(b"%PDF")
    (tmp_path / "thumbs.db").write_bytes(b"sys")

    unloaded = []
    monkeypatch.setattr(organizer, "unload_model", lambda model_name=None: unloaded.append(True))

    organizer.organize_folder(str(tmp_path), dry_run=False, use_ai=False)

    assert (tmp_path / "Archives" / "archive.zip").exists()
    assert (tmp_path / "Documents" / "cours.pdf").exists()
    assert (tmp_path / "thumbs.db").exists()
    assert unloaded == []


def test_organize_folder_nonexistent_path(tmp_path, capsys):
    organizer.organize_folder(str(tmp_path / "dossier_inexistant"))
    assert "n'existe pas" in capsys.readouterr().out


# --- Tests de l'historique et de l'option --undo ---

def test_undo_restores_files_and_cleans_empty_folders(tmp_path):
    (tmp_path / "vacances.jpg").write_bytes(b"img")
    (tmp_path / "cours.pdf").write_bytes(b"%PDF")

    organizer.organize_folder(str(tmp_path), use_ai=False)

    assert (tmp_path / "Images" / "vacances.jpg").exists()
    assert (tmp_path / "Documents" / "cours.pdf").exists()
    assert (tmp_path / organizer.HISTORY_FILENAME).exists()

    organizer.undo_last_organize(str(tmp_path))

    assert (tmp_path / "vacances.jpg").exists()
    assert (tmp_path / "cours.pdf").exists()
    assert not (tmp_path / "Images").exists()
    assert not (tmp_path / "Documents").exists()
    assert not (tmp_path / organizer.HISTORY_FILENAME).exists()


def test_undo_dry_run_does_not_restore_or_delete_history(tmp_path, capsys):
    (tmp_path / "note.txt").write_text("contenu")
    organizer.organize_folder(str(tmp_path), use_ai=False)

    organizer.undo_last_organize(str(tmp_path), dry_run=True)

    assert (tmp_path / "Documents" / "note.txt").exists()
    assert not (tmp_path / "note.txt").exists()
    assert (tmp_path / organizer.HISTORY_FILENAME).exists()
    assert "[Simulation] Documents/note.txt -> note.txt" in capsys.readouterr().out


def test_undo_handles_multiple_sessions_lifo(tmp_path):
    # Session 1
    (tmp_path / "photo1.png").write_bytes(b"png")
    organizer.organize_folder(str(tmp_path), use_ai=False)

    # Session 2
    (tmp_path / "archive.zip").write_bytes(b"zip")
    organizer.organize_folder(str(tmp_path), use_ai=False)

    # Premier --undo : annule uniquement la session 2
    organizer.undo_last_organize(str(tmp_path))
    assert (tmp_path / "archive.zip").exists()
    assert not (tmp_path / "Archives").exists()
    assert (tmp_path / "Images" / "photo1.png").exists()

    # Second --undo : annule la session 1
    organizer.undo_last_organize(str(tmp_path))
    assert (tmp_path / "photo1.png").exists()
    assert not (tmp_path / "Images").exists()
    assert not (tmp_path / organizer.HISTORY_FILENAME).exists()


def test_undo_without_history_prints_message(tmp_path, capsys):
    organizer.undo_last_organize(str(tmp_path))
    assert "Aucun historique" in capsys.readouterr().out
