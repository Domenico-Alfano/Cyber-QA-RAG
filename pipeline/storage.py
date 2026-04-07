'''
Questo modulo gestisce tutto ciò che riguarda MongoDB. 
Il suo compito è salvare i chunk strutturati prodotti da extractor.py e embedder.py,
tenere traccia di quali PDF sono già stati processati, ed esporre funzioni 
di ricerca BM25 per la fase di retrieval.
'''
#struttura chunk
'''
{
    "_id": ObjectId,                    # generato da MongoDB
    "text": "...",                      # testo del chunk
    "headings": ["High Vulnerabilities"],
    "page_start": 2,
    "page_end": 4,
    "labels": ["text", "table"],
    "has_table": true,
    "filename": "report.pdf",
    "language": "en",
    "embedding": [0.021, -0.017, ...],  # 1024 valori float
    "milvus_id": 12345,                 # id del vettore in Milvus (popolato dopo)
    "ingested_at": "2024-01-01T..."     # timestamp di inserimento
}
'''
#stracciamento PDF processati
'''
{
    "_id": ObjectId,
    "filename": "report.pdf",
    "status": "completed",             # "pending", "processing", "completed", "error"
    "chunks_count": 89,
    "language": "en",
    "source": "local",                 # "local" o "minio"
    "ingested_at": "2024-01-01T...",
    "error": null                      # messaggio di errore se status="error"
}'''

from datetime import datetime, timezone
from pymongo import MongoClient, ASCENDING, TEXT
from pymongo.collection import Collection
from bson import ObjectId
from config.settings import settings


def get_db():
    """
    Crea e restituisce la connessione a MongoDB.
    Chiamata ogni volta che serve — pymongo gestisce internamente
    il connection pool, quindi non è costoso chiamarla più volte.
    """
    client = MongoClient(settings.MONGODB_URL)
    return client[settings.MONGODB_DB]


def get_chunks_collection() -> Collection:
    """
    Restituisce la collection dei chunk con gli indici necessari.
    Gli indici vengono creati solo se non esistono già — è idempotente.

    Indice TEXT su 'text' e 'headings': abilita la ricerca BM25
    full-text di MongoDB, che useremo in parallelo alla ricerca
    semantica di Milvus per l'hybrid search.

    Indice su 'filename': permette di trovare velocemente tutti i
    chunk di un PDF specifico — utile per verificare se un file
    è già stato processato e per invalidare la cache quando
    arriva un nuovo PDF.
    """
    db = get_db()
    collection = db[settings.MONGODB_COLLECTION_DOCS]

    # Indice full-text per BM25 search
    collection.create_index(
        [("text", TEXT), ("headings", TEXT)],
        name="text_search_index",
        default_language="none",  # "none" = nessuno stemming, meglio per testi tecnici
                                  # con termini in più lingue e acronimi come CVE, XSS, DDoS
    )

    # Indice su filename per deduplicazione e lookup veloce
    collection.create_index(
        [("filename", ASCENDING)],
        name="filename_index"
    )

    return collection


def is_already_ingested(filename: str) -> bool:
    """
    Controlla se un PDF è già stato processato.
    Usato dal webhook handler per evitare di reingerire lo stesso file.
    Controlla l'esistenza di almeno un chunk con quel filename.
    """
    collection = get_chunks_collection()
    return collection.find_one({"filename": filename}) is not None


def save_chunks(chunks: list[dict]) -> list[str]:
    """
    Salva una lista di chunk su MongoDB.
    Aggiunge automaticamente il timestamp di ingestion.
    Restituisce la lista degli _id MongoDB generati —
    questi ID verranno usati come riferimento in Milvus.

    Usa insert_many per efficienza — una sola operazione
    di rete invece di N operazioni separate.
    """
    if not chunks:
        return []

    collection = get_chunks_collection()

    # Aggiungi timestamp a ogni chunk prima del salvataggio
    now = datetime.now(timezone.utc)
    for chunk in chunks:
        chunk["ingested_at"] = now

    result = collection.insert_many(chunks)

    # Restituisce gli ID come stringhe — più facili da passare
    # a Milvus e da serializzare in JSON
    return [str(id) for id in result.inserted_ids]


def get_chunks_by_ids(mongo_ids: list[str]) -> list[dict]:
    """
    Recupera i chunk completi da MongoDB a partire dagli ID.
    Usato nella fase di ricerca: Milvus trova i vettori rilevanti
    e restituisce i milvus_id, con cui recuperiamo il testo qui.
    """
    collection = get_chunks_collection()
    object_ids = [ObjectId(id) for id in mongo_ids]
    chunks = list(collection.find({"_id": {"$in": object_ids}}))

    # Converti ObjectId in stringa per serializzazione JSON
    for chunk in chunks:
        chunk["_id"] = str(chunk["_id"])

    return chunks


def update_milvus_id(mongo_id: str, milvus_id: int) -> None:
    """
    Aggiorna il chunk MongoDB con l'ID Milvus corrispondente.
    Chiamato dopo il salvataggio in Milvus per creare il collegamento
    bidirezionale tra i due database.
    """
    collection = get_chunks_collection()
    collection.update_one(
        {"_id": ObjectId(mongo_id)},
        {"$set": {"milvus_id": milvus_id}}
    )


def full_text_search(query: str, limit: int = 20) -> list[dict]:
    """
    Ricerca BM25 full-text su MongoDB.
    Trova chunk che contengono i termini esatti della query —
    ottimo per CVE ID, acronimi tecnici, nomi di attori (BEAR, JACKAL).
    Il risultato viene ordinato per score di rilevanza MongoDB.
    Usato in parallelo alla ricerca semantica Milvus nell'hybrid search.
    """
    collection = get_chunks_collection()
    cursor = collection.find(
        {"$text": {"$search": query}},
        {"score": {"$meta": "textScore"}}
    ).sort(
        [("score", {"$meta": "textScore"})]
    ).limit(limit)

    chunks = list(cursor)
    for chunk in chunks:
        chunk["_id"] = str(chunk["_id"])

    return chunks


def delete_chunks_by_filename(filename: str) -> int:
    """
    Elimina tutti i chunk di un PDF specifico.
    Utile se vuoi reingerire un PDF aggiornato o
    rimuovere un documento dal sistema.
    Restituisce il numero di chunk eliminati.
    """
    collection = get_chunks_collection()
    result = collection.delete_many({"filename": filename})
    return result.deleted_count


def get_ingestion_stats() -> dict:
    """
    Restituisce statistiche sull'ingestion per il frontend.
    Usato dall'endpoint GET /status.
    """
    collection = get_chunks_collection()

    total_chunks = collection.count_documents({})
    unique_files = len(collection.distinct("filename"))
    languages = collection.distinct("language")

    # Ultimo PDF processato
    last = collection.find_one(
        {},
        sort=[("ingested_at", -1)]
    )
    last_ingested = last["ingested_at"].isoformat() if last else None

    return {
        "total_chunks":    total_chunks,
        "total_pdfs":      unique_files,
        "languages":       languages,
        "last_ingested_at": last_ingested,
    }