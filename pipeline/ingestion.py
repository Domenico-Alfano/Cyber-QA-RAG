import logging
from pipeline.extractor import extract_chunks
from pipeline.embedder import embed_chunks
from pipeline.storage import is_already_ingested, save_chunks, update_milvus_id, get_ingestion_stats
from pipeline.vector_store import save_embeddings
from cache.query_cache import invalidate_cache

logger = logging.getLogger(__name__)


def ingest_pdf(pdf_path: str, force: bool = False) -> dict:
    """
    Funzione principale — orchestra l'intera pipeline per un singolo PDF.

    Sequenza:
    1. Controlla se il PDF è già stato processato (deduplicazione)
    2. Estrae i chunk con Docling
    3. Genera gli embedding con BGE-M3
    4. Salva il testo e metadati su MongoDB
    5. Salva i vettori su Milvus
    6. Collega i due database tramite milvus_id

    force=True salta il controllo di deduplicazione — utile se vuoi
    reingerire un PDF aggiornato senza eliminarlo manualmente prima.

    Restituisce un dizionario con il risultato dell'operazione.
    """
    from pathlib import Path
    filename = Path(pdf_path).name

    # ── 1. Deduplicazione ────────────────────────────────────────
    if not force and is_already_ingested(filename):
        logger.info(f"[SKIP] {filename} già presente nel database.")
        return {
            "status":   "skipped",
            "filename": filename,
            "reason":   "already_ingested"
        }

    logger.info(f"[START] Ingestion di {filename}")

    # ── 2. Estrazione ────────────────────────────────────────────
    logger.info(f"[1/4] Estrazione chunk con Docling...")
    chunks = extract_chunks(pdf_path)
    logger.info(f"  → {len(chunks)} chunk estratti")

    if not chunks:
        logger.warning(f"[WARN] Nessun chunk estratto da {filename}")
        return {
            "status":   "error",
            "filename": filename,
            "reason":   "no_chunks_extracted"
        }

    # ── 3. Embedding ─────────────────────────────────────────────
    logger.info(f"[2/4] Generazione embedding con BGE-M3...")
    chunks = embed_chunks(chunks)
    logger.info(f"  → Embedding generati per {len(chunks)} chunk")

    # ── 4. Salvataggio MongoDB ────────────────────────────────────
    logger.info(f"[3/4] Salvataggio su MongoDB...")

    # Separa i dati: MongoDB non deve ricevere gli embedding
    # (sono grandi e appartengono a Milvus)
    embeddings = [chunk.pop("embedding") for chunk in chunks]
    mongo_ids = save_chunks(chunks)
    logger.info(f"  → {len(mongo_ids)} chunk salvati su MongoDB")

    # ── 5. Salvataggio Milvus ─────────────────────────────────────
    logger.info(f"[4/4] Salvataggio vettori su Milvus...")
    milvus_ids = save_embeddings(mongo_ids, embeddings)
    logger.info(f"  → {len(milvus_ids)} vettori salvati su Milvus")

    # ── 6. Collegamento MongoDB ↔ Milvus ──────────────────────────
    # Aggiorna ogni chunk MongoDB con il suo ID Milvus corrispondente
    # in modo da poter navigare in entrambe le direzioni
    for mongo_id, milvus_id in zip(mongo_ids, milvus_ids):
        update_milvus_id(mongo_id, milvus_id)

    logger.info(f"[DONE] {filename} ingerito con successo.")


    result = {
        "status":      "success",
        "filename":    filename,
        "chunks":      len(chunks),
        "mongo_ids":   mongo_ids,
        "milvus_ids":  milvus_ids,
    }
    # Invalida la cache DOPO aver costruito result
    from cache.query_cache import invalidate_cache
    invalidate_cache()

    return result


def ingest_all(pdf_paths: list[str], force: bool = False) -> list[dict]:
    """
    Processa una lista di PDF in sequenza.
    Usato per l'ingestion iniziale di tutti i PDF esistenti.
    Restituisce la lista dei risultati di ogni PDF.
    """
    results = []
    for i, pdf_path in enumerate(pdf_paths, 1):
        from pathlib import Path
        filename = Path(pdf_path).name
        logger.info(f"\n[{i}/{len(pdf_paths)}] {filename}")

        result = ingest_pdf(pdf_path, force=force)
        results.append(result)

    # Riepilogo finale
    success  = sum(1 for r in results if r["status"] == "success")
    skipped  = sum(1 for r in results if r["status"] == "skipped")
    errors   = sum(1 for r in results if r["status"] == "error")

    logger.info(f"\n{'='*50}")
    logger.info(f"Completato: {success} successi, {skipped} saltati, {errors} errori")
    logger.info(f"{'='*50}")

    return results
