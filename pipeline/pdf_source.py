from pathlib import Path
from config.settings import settings
from minio_client.client import download_all_pdfs

def get_pdf_paths() -> list[Path]:
    """
    Restituisce la lista di path PDF da processare.
    In base a PDF_SOURCE nel .env, usa i file locali o scarica da MinIO.
    extractor.py non chiama mai questa funzione direttamente —
    è il layer superiore (la pipeline o il webhook handler) a farlo.
    """
    if settings.PDF_SOURCE == "local":
        return _get_local_paths()
    elif settings.PDF_SOURCE == "minio":
        return _get_minio_paths()
    else:
        raise ValueError(f"PDF_SOURCE non valido: {settings.PDF_SOURCE}. Usa 'local' o 'minio'.")


def _get_local_paths() -> list[Path]:
    """
    Legge tutti i PDF dalla directory locale definita in LOCAL_PDF_DIR.
    Utile per sviluppo e test con pochi file.
    """
    pdf_dir = Path(settings.LOCAL_PDF_DIR)
    if not pdf_dir.exists():
        raise FileNotFoundError(f"Directory PDF non trovata: {pdf_dir}")
    
    # Prende tutti i file e filtra per estensione in modo case-insensitive
    # .suffix ritorna l'estensione con il punto, es. ".pdf" o ".PDF"
    paths = [
        f for f in pdf_dir.iterdir()
        if f.is_file() and f.suffix.lower() == ".pdf"
    ]
    
    print(f"[local] Trovati {len(paths)} PDF in {pdf_dir}")
    return paths


def _get_minio_paths() -> list[Path]:
    """
    Scarica i PDF da MinIO nella directory locale temporanea e
    restituisce i path locali. extractor.py lavora sempre su file locali,
    indipendentemente da dove vengono scaricati.
    """

    
    paths = download_all_pdfs(local_dir=settings.LOCAL_PDF_DIR)
    print(f"[minio] Scaricati {len(paths)} PDF in {settings.LOCAL_PDF_DIR}")
    return paths