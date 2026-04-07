from minio import Minio
from pathlib import Path
import logging
from config.settings import settings

logger = logging.getLogger(__name__)


def get_client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE
    )


def list_pdfs() -> list[str]:
    """
    Restituisce la lista dei nomi dei PDF nel bucket MinIO.
    """
    client = get_client()
    objects = client.list_objects(settings.MINIO_BUCKET, recursive=True)
    return [
        obj.object_name
        for obj in objects
        if obj.object_name.lower().endswith('.pdf')
    ]


def download_pdf(object_name: str, local_dir: str) -> Path:
    """
    Scarica un singolo PDF da MinIO nella directory locale.
    Restituisce il path locale del file scaricato.
    """
    client = get_client()
    local_path = Path(local_dir) / Path(object_name).name

    client.fget_object(
        settings.MINIO_BUCKET,
        object_name,
        str(local_path)
    )

    logger.info(f"[MINIO] Scaricato: {object_name} → {local_path}")
    return local_path


def download_all_pdfs(local_dir: str) -> list[Path]:
    """
    Scarica tutti i PDF dal bucket MinIO che non sono già presenti
    nella directory locale. Restituisce i path locali.
    """
    Path(local_dir).mkdir(parents=True, exist_ok=True)
    pdf_names = list_pdfs()
    downloaded = []

    for name in pdf_names:
        local_path = Path(local_dir) / Path(name).name

        # Salta se già presente in locale
        if local_path.exists():
            logger.info(f"[MINIO] Già presente: {local_path.name}")
            downloaded.append(local_path)
            continue

        try:
            path = download_pdf(name, local_dir)
            downloaded.append(path)
        except Exception as e:
            logger.error(f"[MINIO] Errore download {name}: {e}")

    logger.info(f"[MINIO] {len(downloaded)} PDF disponibili in {local_dir}")
    return downloaded
