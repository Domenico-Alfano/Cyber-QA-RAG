'''
Questo modulo combina i risultati di BM25 (MongoDB) e ricerca semantica 
(Milvus) in un unico risultato ordinato per rilevanza. 
'''
import logging
from pipeline.storage import full_text_search, get_chunks_by_ids
from pipeline.vector_store import search_similar
from pipeline.embedder import embed_text

logger = logging.getLogger(__name__)


def hybrid_search(query: str, limit: int = 10) -> list[dict]:
    """
    Combina ricerca BM25 e ricerca semantica in un unico risultato.

    BM25 trova i chunk con i termini esatti della query —
    ottimo per CVE ID, nomi di attori, acronimi tecnici.

    La ricerca semantica trova i chunk concettualmente simili
    anche se usano parole diverse — ottimo per varianti linguistiche,
    sinonimi, testi in italiano che descrivono concetti inglesi.

    I risultati vengono uniti, deduplicati e ordinati per score
    combinato prima di essere restituiti.
    """

    # ── 1. BM25 su MongoDB ────────────────────────────────────────
    logger.info(f"[BM25] Ricerca: '{query}'")
    bm25_results = full_text_search(query, limit=limit * 2)
    logger.info(f"  → {len(bm25_results)} risultati BM25")

    # ── 2. Ricerca semantica su Milvus ────────────────────────────
    logger.info(f"[SEMANTIC] Ricerca: '{query}'")
    query_embedding = embed_text(query)
    semantic_results = search_similar(query_embedding, limit=limit * 2)
    logger.info(f"  → {len(semantic_results)} risultati semantici")

    # Recupera il testo completo dei chunk trovati da Milvus
    semantic_mongo_ids = [r["mongo_id"] for r in semantic_results]
    semantic_chunks = get_chunks_by_ids(semantic_mongo_ids)

    # Costruisci un dizionario id → score per i risultati semantici
    semantic_scores = {r["mongo_id"]: r["score"] for r in semantic_results}

    # ── 3. Unione e deduplicazione ────────────────────────────────
    # Usiamo un dizionario per deduplicare per _id MongoDB.
    # Se un chunk appare in entrambe le ricerche, sommiamo gli score
    # normalizzati — questo lo fa salire in cima alla lista.
    merged = {}

    # Aggiungi risultati BM25 — normalizziamo lo score MongoDB (0-N)
    # dividendo per il massimo score trovato
    if bm25_results:
        max_bm25 = max(r.get("score", 1) for r in bm25_results)
        for chunk in bm25_results:
            cid = chunk["_id"]
            normalized_score = chunk.get("score", 0) / max_bm25 if max_bm25 > 0 else 0
            merged[cid] = {
                **chunk,
                "bm25_score":     normalized_score,
                "semantic_score": 0.0,
                "combined_score": normalized_score,
                "sources":        ["bm25"],
            }

    # Aggiungi risultati semantici — lo score COSINE è già 0-1
    for chunk in semantic_chunks:
        cid = chunk["_id"]
        sem_score = semantic_scores.get(cid, 0.0)

        if cid in merged:
            # Chunk presente in entrambe le ricerche — somma gli score
            # e segna entrambe le sorgenti
            merged[cid]["semantic_score"] = sem_score
            merged[cid]["combined_score"] += sem_score
            merged[cid]["sources"].append("semantic")
        else:
            merged[cid] = {
                **chunk,
                "bm25_score":     0.0,
                "semantic_score": sem_score,
                "combined_score": sem_score,
                "sources":        ["semantic"],
            }

    # ── 4. Ordinamento per score combinato ────────────────────────
    ranked = sorted(
        merged.values(),
        key=lambda x: x["combined_score"],
        reverse=True
    )

    # Restituisce solo i top `limit` risultati
    top_results = ranked[:limit]

    logger.info(f"[HYBRID] {len(top_results)} risultati finali "
                f"(BM25: {len(bm25_results)}, "
                f"Semantic: {len(semantic_results)}, "
                f"Overlap: {sum(1 for r in top_results if len(r['sources']) > 1)})")

    return top_results