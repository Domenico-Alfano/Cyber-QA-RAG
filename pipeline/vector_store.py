from pymilvus import MilvusClient, DataType
from config.settings import settings


def get_client() -> MilvusClient:
    """
    Restituisce il client Milvus in base alla modalità configurata.
    
    Lite:       usa un file locale — nessun server necessario.
                Perfetto per sviluppo e test.
    Standalone: si connette a un server Milvus remoto o locale via Docker.
                Usato in produzione.
    
    Cambiare modalità richiede solo di modificare MILVUS_MODE nel .env —
    il resto del codice rimane invariato.
    """
    if settings.MILVUS_MODE == "lite":
        return MilvusClient(settings.MILVUS_LITE_PATH)
    else:
        return MilvusClient(
            uri=f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
        )


def ensure_collection() -> None:
    """
    Crea la collection Milvus se non esiste già.
    Idempotente — sicuro da chiamare più volte.
    
    La collection ha tre campi:
    - id:         chiave primaria autogenerata da Milvus
    - embedding:  vettore float da 1024 dimensioni (BGE-M3)
    - mongo_id:   stringa con l'_id MongoDB del chunk corrispondente
                  È il ponte tra Milvus (trova i vettori simili)
                  e MongoDB (recupera il testo completo)
    
    L'indice HNSW è l'algoritmo di ricerca approssimativa più usato
    per vettori densi. COSINE è la metrica di distanza corretta per
    embedding normalizzati come quelli di BGE-M3.
    """
    client = get_client()

    if client.has_collection(settings.MILVUS_COLLECTION):
        return  # esiste già, non fare nulla

    schema = client.create_schema(auto_id=True, enable_dynamic_field=False)

    schema.add_field(
        field_name="id",
        datatype=DataType.INT64,
        is_primary=True,
        auto_id=True
    )
    schema.add_field(
        field_name="embedding",
        datatype=DataType.FLOAT_VECTOR,
        dim=settings.EMBEDDING_DIM
    )
    schema.add_field(
        field_name="mongo_id",
        datatype=DataType.VARCHAR,
        max_length=24  # lunghezza fissa degli ObjectId MongoDB
    )

    # Indice HNSW per ricerca approssimativa veloce
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="embedding",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 16, "efConstruction": 200}
        # M: numero di connessioni per nodo — più alto = più preciso ma più lento
        # efConstruction: qualità della costruzione dell'indice — default ragionevole
    )

    client.create_collection(
        collection_name=settings.MILVUS_COLLECTION,
        schema=schema,
        index_params=index_params
    )

    print(f"Collection '{settings.MILVUS_COLLECTION}' creata.")


def save_embeddings(mongo_ids: list[str], embeddings: list[list[float]]) -> list[int]:
    """
    Salva i vettori in Milvus insieme all'ID MongoDB corrispondente.
    Restituisce la lista degli ID Milvus generati automaticamente.
    
    Chiamato subito dopo save_chunks() in MongoDB — i due salvataggi
    avvengono in sequenza e i loro ID vengono collegati tramite
    update_milvus_id() in storage.py.
    """
    ensure_collection()
    client = get_client()

    data = [
        {"embedding": emb, "mongo_id": mid}
        for emb, mid in zip(embeddings, mongo_ids)
    ]

    result = client.insert(
        collection_name=settings.MILVUS_COLLECTION,
        data=data
    )

    return result["ids"]


def search_similar(query_embedding: list[float], limit: int = 20) -> list[dict]:
    """
    Cerca i chunk più simili semanticamente alla query.
    Restituisce una lista di dizionari con mongo_id e score di similarità.
    
    limit=20 è volutamente alto — passiamo più risultati del necessario
    al reranker che li filtrerà e li ordinerà insieme ai risultati BM25.
    
    Lo score COSINE va da -1 a 1, ma con embedding normalizzati
    è praticamente sempre tra 0 e 1. Più alto = più simile.
    """
    ensure_collection()
    client = get_client()

    results = client.search(
        collection_name=settings.MILVUS_COLLECTION,
        data=[query_embedding],
        limit=limit,
        output_fields=["mongo_id"],
        search_params={"ef": 100}  # ef: qualità della ricerca — più alto = più preciso
    )

    return [
        {
            "mongo_id": hit["entity"]["mongo_id"],
            "score":    hit["distance"]
        }
        for hit in results[0]
    ]


def delete_embeddings_by_mongo_ids(mongo_ids: list[str]) -> None:
    """
    Elimina i vettori Milvus corrispondenti agli ID MongoDB forniti.
    Chiamato insieme a delete_chunks_by_filename() in storage.py
    per mantenere i due database sincronizzati.
    """
    client = get_client()
    client.delete(
        collection_name=settings.MILVUS_COLLECTION,
        filter=f"mongo_id in {mongo_ids}"
    )


def get_collection_stats() -> dict:
    """
    Restituisce statistiche sulla collection per il frontend.
    Usato dall'endpoint GET /status insieme a get_ingestion_stats().
    """
    ensure_collection()
    client = get_client()
    # Forza il flush prima di leggere le statistiche
    client.flush(settings.MILVUS_COLLECTION)

    stats = client.get_collection_stats(settings.MILVUS_COLLECTION)
    return {"total_vectors": stats["row_count"]}