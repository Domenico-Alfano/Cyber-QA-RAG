import logging
from datetime import datetime, timezone
from pymongo import MongoClient
from bson import ObjectId
from config.settings import settings
from pipeline.embedder import embed_text

logger = logging.getLogger(__name__)


def get_cache_collection():
    client = MongoClient(settings.MONGODB_URL)
    db = client[settings.MONGODB_DB]
    collection = db[settings.MONGODB_COLLECTION_CACHE]

    # Indice su created_at per pulizia automatica delle query vecchie
    collection.create_index("created_at", expireAfterSeconds=60*60*24*30)  # 30 giorni
    return collection


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """
    Calcola la similarità coseno tra due vettori già normalizzati.
    Con embedding BGE-M3 normalizzati è equivalente al prodotto scalare.
    """
    return sum(a * b for a, b in zip(v1, v2))


def find_similar_query(query: str) -> dict | None:
    """
    Cerca una query simile nella cache.
    Restituisce il risultato cached se trova una query con
    similarità coseno >= CACHE_SIMILARITY_THRESHOLD, None altrimenti.
    """
    if not settings.CACHE_ENABLED:
        return None

    query_embedding = embed_text(query)
    collection = get_cache_collection()

    # Recupera tutte le query cached — con poche centinaia di query
    # è accettabile. Con volumi maggiori si userebbe Milvus anche per la cache.
    cached_queries = list(collection.find({}, {"query": 1, "embedding": 1, "result": 1}))

    best_match = None
    best_score = 0.0

    for cached in cached_queries:
        if "embedding" not in cached:
            continue

        score = _cosine_similarity(query_embedding, cached["embedding"])

        if score > best_score:
            best_score = score
            best_match = cached

    if best_score >= settings.CACHE_SIMILARITY_THRESHOLD:
        logger.info(f"[CACHE] Hit — score: {best_score:.4f} | query: '{best_match['query']}'")
        return best_match["result"]

    logger.info(f"[CACHE] Miss — best score: {best_score:.4f}")
    return None


def save_to_cache(query: str, result: dict) -> None:
    """
    Salva il risultato di una query nella cache.
    Salva anche l'embedding della query per il confronto futuro.
    """
    if not settings.CACHE_ENABLED:
        return

    collection = get_cache_collection()
    query_embedding = embed_text(query)

    collection.insert_one({
        "query":      query,
        "embedding":  query_embedding,
        "result":     result,
        "created_at": datetime.now(timezone.utc)
    })

    logger.info(f"[CACHE] Salvata query: '{query}'")


def invalidate_cache() -> int:
    """
    Svuota tutta la cache.
    Chiamato quando vengono aggiunti nuovi PDF — i risultati
    cached potrebbero non includere informazioni dai nuovi documenti.
    """
    collection = get_cache_collection()
    result = collection.delete_many({})
    logger.info(f"[CACHE] Invalidata — {result.deleted_count} query rimosse")
    return result.deleted_count


def get_cache_stats() -> dict:
    collection = get_cache_collection()
    return {
        "cached_queries": collection.count_documents({}),
        "cache_enabled":  settings.CACHE_ENABLED,
        "threshold":      settings.CACHE_SIMILARITY_THRESHOLD,
    }