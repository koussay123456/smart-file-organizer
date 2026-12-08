import pytest
import requests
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

def test_organize_folder_dry_run_does_not_modify_files(tmp_path, monkeypatch, capsys):
    # Préparation des fichiers de test (y compris système et caché)
    (tmp_path / "photo.jpg").write_bytes(b"img")
    (tmp_path / "doc1.pdf").write_bytes(b"%PDF")
    (tmp_path / "doc2.pdf").write_bytes(b"%PDF")
    (tmp_path / "desktop.ini").write_text("system")
    (tmp_path / ".env").write_text("hidden")

    unloaded = []
    monkeypatch.setattr(organizer, "extract_pdf_text", lambda path: "Contenu PDF simulé")
    monkeypatch.setattr(
        organizer, "generate_smart_name", lambda text, stem, model_name=None: "cours_ia"
    )
    monkeypatch.setattr(organizer, "unload_model", lambda model_name=None: unloaded.append(True))

    organizer.organize_folder(str(tmp_path), dry_run=True)

    # Aucun fichier ne doit avoir été déplacé et aucun sous-dossier créé
    assert (tmp_path / "photo.jpg").exists()
    assert (tmp_path / "doc1.pdf").exists()
    assert (tmp_path / "doc2.pdf").exists()
    assert not (tmp_path / "Images").exists()
    assert not (tmp_path / "Documents").exists()

    # Le modèle GPU doit tout de même être déchargé après l'analyse PDF
    assert unloaded == [True]

    output = capsys.readouterr().out
    assert "[Simulation] photo.jpg -> Images/photo.jpg" in output
    assert "[Simulation] doc1.pdf -> Documents/cours_ia.pdf" in output
    assert "[Simulation] doc2.pdf -> Documents/cours_ia_1.pdf" in output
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
