import logging
from pathlib import Path
from config.settings import settings
from minio_client.client import download_pdf
from pipeline.ingestion import ingest_pdf

logger = logging.getLogger(__name__)


def handle_minio_event(payload: dict) -> dict:
    """
    Processa l'evento MinIO ricevuto dal webhook.
    Scarica il PDF e avvia l'ingestion.

    MinIO manda eventi in formato S3-compatible:
    {
      "Records": [{
        "s3": {
          "object": { "key": "nome_file.pdf" }
        }
      }]
    }
    """
    try:
        records = payload.get("Records", [])
        if not records:
            return {"status": "ignored", "reason": "no records in payload"}

        results = []
        for record in records:
            object_key = record.get("s3", {}).get("object", {}).get("key", "")

            if not object_key.lower().endswith(".pdf"):
                logger.info(f"[WEBHOOK] Ignorato (non PDF): {object_key}")
                continue

            logger.info(f"[WEBHOOK] Nuovo PDF rilevato: {object_key}")

            # Scarica da MinIO in locale
            local_path = download_pdf(object_key, settings.LOCAL_PDF_DIR)

            # Avvia ingestion
            result = ingest_pdf(str(local_path))
            results.append(result)
            logger.info(f"[WEBHOOK] Ingestion completata: {result}")

        return {"status": "processed", "results": results}

    except Exception as e:
        logger.error(f"[WEBHOOK] Errore: {e}")
        return {"status": "error", "reason": str(e)}
