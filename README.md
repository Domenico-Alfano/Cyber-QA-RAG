## per cancellare i db
from pymongo import MongoClient
client = MongoClient("mongodb://localhost:27017")
db = client["cybersec_rag"]
db["documents"].drop()
db["query_cache"].drop()

from pymilvus import MilvusClient
client = MilvusClient(uri="http://localhost:19530")
client.drop_collection("cybersec_chunks")

## avviare ingestion Via API
curl -X POST http://localhost:8000/api/ingest/all \
  -H "Content-Type: application/json" \
  -d '{}'
  
## avviare ingestion da python
cd root del progetto
source .venv/bin/activate

python3 - <<'EOF'
import sys, logging
sys.path.insert(0, ".")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
from pipeline.pdf_source import get_pdf_paths
from pipeline.ingestion import ingest_all
paths = get_pdf_paths()
print(f"PDF trovati: {len(paths)}")
results = ingest_all([str(p) for p in paths])
EOF

# Cyber&QA RAG — Blueprint Completo

## Indice

1. [Panoramica del progetto](#1-panoramica-del-progetto)
2. [Flusso dati completo](#2-flusso-dati-completo)
3. [File di configurazione](#3-file-di-configurazione)
4. [Pipeline — Estrazione e indicizzazione](#4-pipeline--estrazione-e-indicizzazione)
5. [Search — Ricerca ibrida](#5-search--ricerca-ibrida)
6. [LLM — Sintesi](#6-llm--sintesi)
7. [Cache](#7-cache)
8. [MinIO — Sorgente PDF remota](#8-minio--sorgente-pdf-remota)
9. [API — FastAPI](#9-api--fastapi)
10. [Frontend](#10-frontend)
11. [Come si incastrano i moduli](#11-come-si-incastrano-i-moduli)
12. [Passaggio da locale a produzione](#12-passaggio-da-locale-a-produzione)
13. [Operazioni di manutenzione](#13-operazioni-di-manutenzione)
14. [Schema della directory](#14-schema-della-directory)

---

## 1. Panoramica del progetto

CyberSec RAG è un sistema di **Retrieval-Augmented Generation** specializzato in cybersecurity. Permette a un utente di fare domande in linguaggio naturale (italiano o inglese) su un corpus di centinaia di PDF tecnici e ricevere risposte strutturate con indicazione delle fonti.

### Tecnologie principali

| Tecnologia | Ruolo |
|---|---|
| **Docling** | Estrazione testo strutturato dai PDF |
| **BGE-M3** | Generazione embedding multilingua (locale) |
| **MongoDB** | Storage testo, metadati, cache query |
| **Milvus** | Vector database per ricerca semantica |
| **FastAPI** | Backend REST API |
| **Groq** | LLM cloud per sintesi finale |
| **MinIO** | Object storage per PDF su server |

### Principi di progettazione

- **Completezza prima della velocità** — ogni query deve trovare tutti i documenti rilevanti
- **Nessun LLM nella fase di indicizzazione** — l'estrazione è interamente locale e gratuita
- **Separazione delle responsabilità** — ogni modulo fa una sola cosa
- **Configurazione via `.env`** — zero modifiche al codice per passare da locale a produzione

---

## 2. Flusso dati completo

### Fase 1 — Ingestion (offline, eseguita una volta sola)

```
PDF (locale o MinIO)
        │
        ▼
pdf_source.py          → decide da dove leggere i PDF
        │
        ▼
extractor.py           → Docling converte PDF in chunk strutturati
        │                 ogni chunk = testo + heading + pagine + labels + lingua
        ▼
embedder.py            → BGE-M3 aggiunge un vettore da 1024 numeri a ogni chunk
        │
        ├──▶ storage.py        → salva testo + metadati su MongoDB
        │                         restituisce lista di mongo_id
        │
        └──▶ vector_store.py   → salva i vettori su Milvus
                                  collega ogni vettore al suo mongo_id
```

### Fase 2 — Query (real-time, a ogni domanda dell'utente)

```
Query utente
        │
        ▼
query_cache.py         → controlla se esiste una query simile in cache
        │                 (embedding coseno >= soglia)
        ├── HIT  ──────▶ risposta immediata dalla cache
        │
        └── MISS
                │
                ▼
        retriever.py   → hybrid search:
                │         BM25 su MongoDB (termini esatti)
                │         + ricerca semantica su Milvus (significato)
                │         risultati uniti e ordinati per score combinato
                ▼
        reranker.py    → filtra chunk rumorosi
                │         (score basso, testo troppo corto, pattern noise)
                ▼
        synthesis.py   → Groq riceve i chunk e risponde in italiano
                │         cita nome file e pagina per ogni informazione
                ▼
        query_cache.py → salva il risultato per le prossime query simili
```

---

## 3. File di configurazione

### `config/settings.py`

**Scopo:** unico punto di verità per tutti i parametri del sistema. Tutti gli altri moduli importano `settings` da qui invece di avere valori hardcodati.

**Come funziona:** usa `pydantic-settings` che legge i valori dal file `.env` con priorità assoluta sui default Python. Se una variabile non è nel `.env`, viene usato il default della classe.

```python
from config.settings import settings
print(settings.MONGODB_URL)   # "mongodb://localhost:27017"
print(settings.OLLAMA_MODEL)  # "llama3.1:8b-instruct-q4_K_M"
```

**Variabili principali e cosa controllano:**

| Variabile | Default | Effetto |
|---|---|---|
| `PDF_SOURCE` | `"local"` | `"local"` legge da `data/pdfs/`, `"minio"` scarica dal bucket |
| `LOCAL_PDF_DIR` | calcolato da PROJECT_ROOT | path assoluto della directory PDF locale |
| `MILVUS_MODE` | `"standalone"` | `"lite"` usa file locale, `"standalone"` usa server Docker |
| `MILVUS_HOST` | `"localhost"` | indirizzo del server Milvus |
| `MILVUS_PORT` | `19530` | porta del server Milvus |
| `MONGODB_URL` | `"mongodb://localhost:27017"` | connessione MongoDB |
| `EMBEDDING_MODEL` | `"BAAI/bge-m3"` | modello HuggingFace per gli embedding |
| `CHUNK_MAX_TOKENS` | `512` | dimensione massima chunk in token |
| `OLLAMA_MODEL` | `"llama3.1:8b-instruct-q4_K_M"` | modello Ollama (non più usato nel flusso principale) |
| `LLM_PROVIDER` | `"groq"` | provider LLM cloud per sintesi |
| `LLM_API_KEY` | `None` | API key Groq (solo nel `.env`, mai nel codice) |
| `LLM_MODEL` | `"llama-3.1-8b-instant"` | modello Groq |
| `CACHE_SIMILARITY_THRESHOLD` | `0.92` | soglia coseno per considerare due query uguali |
| `CACHE_ENABLED` | `True` | abilita/disabilita la cache |

**`PROJECT_ROOT`** è una variabile di modulo (fuori dalla classe) che calcola automaticamente il path assoluto della root del progetto usando `Path(__file__).parent.parent`. Questo garantisce che i path funzionino indipendentemente da dove viene eseguito il codice.

### `.env`

**Scopo:** contiene i segreti e i valori che cambiano tra ambienti. Non viene mai committato su git.

```bash
# Sorgente PDF
PDF_SOURCE=local

# MinIO (solo se PDF_SOURCE=minio)
MINIO_ENDPOINT=ip_server:9000
MINIO_ACCESS_KEY=chiave
MINIO_SECRET_KEY=secret
MINIO_BUCKET=nome_bucket

# Milvus
MILVUS_MODE=standalone
MILVUS_HOST=localhost
MILVUS_PORT=19530

# LLM
LLM_PROVIDER=groq
LLM_API_KEY=gsk_...
LLM_MODEL=llama-3.1-8b-instant
```

---

## 4. Pipeline — Estrazione e indicizzazione

### `pipeline/pdf_source.py`

**Scopo:** router che decide da dove leggere i PDF. È l'unico modulo che conosce la differenza tra locale e MinIO — tutti gli altri ricevono sempre un path locale.

**Funzioni:**

**`get_pdf_paths() → list[Path]`**
Legge `settings.PDF_SOURCE` e chiama la funzione appropriata. Restituisce una lista di `Path` oggetti che puntano a file locali. Chiamata da `api/routes/ingest.py` quando si avvia l'ingestion.

**`_get_local_paths() → list[Path]`**
Itera sulla directory `settings.LOCAL_PDF_DIR` e restituisce tutti i file con estensione `.pdf` (case-insensitive — trova `.pdf`, `.PDF`, `.Pdf` ecc.). Usa `f.suffix.lower() == ".pdf"` invece di `glob("*.pdf")` per questo motivo.

**`_get_minio_paths() → list[Path]`**
Importa `download_all_pdfs` da `minio_client.client` e scarica tutti i PDF del bucket nella directory locale. Restituisce i path locali dei file scaricati. L'import è dentro la funzione (non a livello di modulo) per evitare errori se la libreria `minio` non è configurata quando si usa la modalità locale.

---

### `pipeline/extractor.py`

**Scopo:** trasforma un PDF in una lista di chunk strutturati con metadati. Non sa nulla di MongoDB, Milvus o embedding — fa solo estrazione e strutturazione.

**Funzioni:**

**`build_converter() → DocumentConverter`**
Costruisce l'oggetto Docling con le opzioni definite in `settings`. Le opzioni chiave:
- `do_ocr=False` — disabilita OCR (solo per PDF con testo selezionabile, non scansionati)
- `do_table_structure=True` — analizza la struttura interna delle tabelle (righe, colonne, celle)
- `TableFormerMode.ACCURATE` — usa il modello più preciso per le tabelle (più lento ma essenziale per tabelle CVE)
- `do_cell_matching=True` — migliora ulteriormente la qualità dell'estrazione celle

**`build_chunker() → HybridChunker`**
Costruisce il chunker Docling. "Hybrid" significa che rispetta i confini semantici del documento (sezioni, heading) E garantisce che nessun chunk superi `max_tokens`. I label esclusi (`PAGE_HEADER`, `PAGE_FOOTER`, `FOOTNOTE`, `CAPTION`, `DOCUMENT_INDEX`) vengono rimossi prima di costruire i chunk.

**`detect_document_language(text: str) → str`**
Usa `langdetect` per rilevare la lingua. Riceve solo i primi 2000 caratteri del documento — sufficienti per una decisione affidabile e più veloci da processare. Restituisce codice ISO 639-1 (`"it"`, `"en"`) o `"unknown"` in caso di errore. La lingua viene rilevata **sull'intero documento**, non su ogni chunk, perché testi tecnici con codice e acronimi sono ambigui per langdetect.

**`extract_chunks(pdf_path: str) → list[dict]`**
Funzione principale. Sequenza interna:
1. Verifica che il file esista
2. `converter.convert()` — Docling processa il PDF (operazione più lenta, 5-60 secondi per PDF)
3. `export_to_markdown(included_content_layers={ContentLayer.BODY})` — esporta solo il corpo principale escludendo header/footer/watermark
4. `detect_document_language()` — rileva la lingua una volta sola
5. `chunker.chunk()` — divide il documento in chunk semantici
6. Per ogni chunk costruisce un dizionario con: `text`, `headings`, `page_start`, `page_end`, `labels`, `has_table`, `filename`, `language`

**`_extract_in_batches(converter, path, batch_size=50) → list[dict]`**
Fallback per PDF molto grandi (400+ pagine) che causano `std::bad_alloc`. Processa il PDF 50 pagine alla volta, rileva la lingua solo sul primo batch, aggrega tutti i chunk.

**`_chunks_from_result(result, path, doc_language) → list[dict]`**
Funzione helper estratta per essere riusata da entrambi i flussi (normale e batch). Itera sui chunk Docling e costruisce i dizionari strutturati.

**Struttura di ogni chunk restituito:**
```python
{
    "text": "contenuto testuale del chunk",
    "headings": ["High Vulnerabilities"],     # heading padre nel documento
    "page_start": 2,                           # prima pagina coperta
    "page_end": 4,                             # ultima pagina coperta
    "labels": ["text", "table"],               # tipi di elementi presenti
    "has_table": True,                         # True se contiene almeno una tabella
    "filename": "documento.pdf",               # nome del file sorgente
    "language": "en",                          # lingua rilevata sull'intero documento
}
```

---

### `pipeline/embedder.py`

**Scopo:** aggiunge il vettore di embedding a ogni chunk. Trasforma il testo in numeri che rappresentano il significato semantico nello spazio vettoriale.

**Come funziona BGE-M3:** ogni stringa di testo viene trasformata in un vettore di 1024 numeri decimali. Due testi con significato simile producono vettori "vicini" — questa vicinanza si misura con la similarità coseno. Il modello è multilingua: "attacco DDoS" e "distributed denial of service attack" producono vettori vicini anche se in lingue diverse.

**`_model`** è caricato a livello di modulo (non dentro le funzioni) per evitare di ricrearlo ad ogni chiamata — caricare il modello da disco richiede diversi secondi.

**`embed_text(text: str) → list[float]`**
Trasforma una singola stringa in vettore. `normalize_embeddings=True` normalizza il vettore (lunghezza = 1) rendendo la similarità coseno equivalente al prodotto scalare — più veloce e numericamente stabile. `.tolist()` converte il numpy array in lista Python serializzabile in JSON/MongoDB.

**`embed_chunks(chunks: list[dict]) → list[dict]`**
Itera sui chunk e aggiunge il campo `"embedding"` a ciascuno. Modifica i chunk in-place (non crea copie) per efficienza. Il campo `"language"` non viene più calcolato qui — viene già popolato da `extractor.py`.

---

### `pipeline/storage.py`

**Scopo:** tutto ciò che riguarda MongoDB. Salva i chunk, gestisce la deduplicazione, fornisce la ricerca full-text BM25.

**`get_db()`** e **`get_chunks_collection()`**
Creano la connessione MongoDB. `pymongo` gestisce internamente il connection pool — chiamarle più volte non è costoso. `get_chunks_collection()` crea gli indici se non esistono (idempotente):
- Indice TEXT su `text` e `headings` con `default_language="none"` — "none" disabilita lo stemming linguistico, essenziale per testi tecnici con termini in più lingue, acronimi come CVE, XSS, DDoS che non devono essere trasformati
- Indice su `filename` — permette lookup veloce per verificare se un PDF è già stato processato

**`is_already_ingested(filename: str) → bool`**
Controlla se esiste almeno un chunk con quel filename. Usato da `ingestion.py` per la deduplicazione.

**`save_chunks(chunks: list[dict]) → list[str]`**
Aggiunge `ingested_at` (timestamp UTC) a ogni chunk e li inserisce tutti in una sola operazione `insert_many` — molto più efficiente di N insert separati. Restituisce gli `_id` MongoDB come stringhe (ObjectId → str per serializzazione JSON).

**IMPORTANTE:** prima di chiamare `save_chunks()`, `ingestion.py` rimuove il campo `"embedding"` dai chunk con `chunk.pop("embedding")`. MongoDB non deve ricevere i vettori — appartengono a Milvus. Questo mantiene MongoDB leggero e veloce.

**`get_chunks_by_ids(mongo_ids: list[str]) → list[dict]`**
Recupera chunk completi da MongoDB dati gli ID. Usato nella fase di ricerca: Milvus trova i vettori simili e restituisce i `mongo_id`, con cui si recupera il testo completo.

**`update_milvus_id(mongo_id: str, milvus_id: int) → None`**
Aggiorna un chunk MongoDB con il suo ID Milvus. Crea il collegamento bidirezionale tra i due database: MongoDB conosce il suo `milvus_id`, Milvus conosce il suo `mongo_id`.

**`full_text_search(query: str, limit: int) → list[dict]`**
Ricerca BM25 nativa MongoDB tramite l'operatore `$text`. Trova chunk che contengono i termini esatti della query. Ordinata per `textScore` — MongoDB assegna uno score basato sulla frequenza e posizione dei termini. Ottima per CVE ID (`CVE-2024-1234`), nomi di attori (`BEAR`, `JACKAL`), acronimi tecnici.

**`delete_chunks_by_filename(filename: str) → int`**
Elimina tutti i chunk di un PDF. Usato per la pulizia e per reingerire PDF aggiornati.

**`get_ingestion_stats() → dict`**
Restituisce statistiche per il frontend: totale chunk, PDF unici, lingue presenti, timestamp ultima ingestion.

---

### `pipeline/vector_store.py`

**Scopo:** tutto ciò che riguarda Milvus. Salva i vettori, esegue la ricerca semantica per similarità.

**`get_client() → MilvusClient`**
Crea il client Milvus in base a `settings.MILVUS_MODE`:
- `"lite"` → file locale `.db` (sviluppo senza Docker)
- `"standalone"` → server Docker via HTTP

**`ensure_collection() → None`**
Crea la collection se non esiste. Idempotente — sicuro da chiamare più volte. Schema della collection:
- `id` (INT64, primary key, auto_id) — generato automaticamente da Milvus
- `embedding` (FLOAT_VECTOR, dim=1024) — il vettore BGE-M3
- `mongo_id` (VARCHAR, max_length=24) — l'ObjectId MongoDB come stringa

L'indice HNSW (Hierarchical Navigable Small World) è l'algoritmo standard per ricerca approssimativa su vettori densi. Parametri:
- `M=16` — connessioni per nodo nell'indice (più alto = più preciso ma più lento da costruire)
- `efConstruction=200` — qualità della costruzione (più alto = indice migliore)
- `metric_type="COSINE"` — misura la similarità con la formula coseno, corretta per embedding normalizzati

**`save_embeddings(mongo_ids, embeddings) → list[int]`**
Salva i vettori in Milvus. Ogni record è `{embedding: [...], mongo_id: "..."}`. Restituisce gli ID Milvus autogenerati.

**`search_similar(query_embedding, limit=20) → list[dict]`**
Cerca i chunk più vicini al vettore della query. `limit=20` è volutamente alto — restituisce più risultati del necessario perché il reranker li filtrerà. Parametro `ef=100` nella ricerca: più alto = più preciso ma più lento.

**`get_collection_stats() → dict`**
Chiama `flush()` prima di leggere le statistiche — Milvus bufferizza i dati in memoria e non aggiorna immediatamente il conteggio senza flush esplicito.

---

### `pipeline/ingestion.py`

**Scopo:** orchestratore dell'intera pipeline. Chiama in sequenza tutti i moduli precedenti e gestisce deduplicazione, logging e invalidazione cache.

**`ingest_pdf(pdf_path: str, force: bool = False) → dict`**
Funzione principale. Sequenza interna:
1. Controlla `is_already_ingested()` — salta se già presente (a meno che `force=True`)
2. `extract_chunks()` — Docling estrae i chunk
3. `embed_chunks()` — BGE-M3 aggiunge gli embedding
4. `chunk.pop("embedding")` per ogni chunk — **separa i vettori dal testo prima di salvare**
5. `save_chunks()` → MongoDB, ottieni `mongo_ids`
6. `save_embeddings()` → Milvus, ottieni `milvus_ids`
7. `update_milvus_id()` per ogni coppia — collega i due database
8. `invalidate_cache()` — invalida la cache perché ci sono nuovi documenti
9. Restituisce dizionario con status, filename, numero chunk, liste ID

**Perché `chunk.pop("embedding")` al punto 4?**
MongoDB non deve ricevere i vettori da 1024 float perché li renderebbe lenti da recuperare e occuperebbero molto spazio. I vettori vivono in Milvus che è ottimizzato per quello scopo. Il collegamento tra i due avviene tramite gli ID.

**`ingest_all(pdf_paths, force) → list[dict]`**
Itera su una lista di path, chiama `ingest_pdf()` per ognuno, stampa il riepilogo finale.

---

## 5. Search — Ricerca ibrida

### `search/retriever.py`

**Scopo:** combina i risultati di due sistemi di ricerca diversi in un unico risultato ordinato per rilevanza.

**Perché hybrid search?**
- BM25 è ottimo per termini esatti: `CVE-2024-1234`, `GENESIS PANDA`, `SQL injection` → trova il chunk che contiene esattamente queste parole
- La ricerca semantica è ottima per varianti: "attacco volumetrico" trova chunk che parlano di DDoS, "saturazione banda" trova chunk su flooding — anche se le parole esatte non ci sono

**`hybrid_search(query: str, limit: int) → list[dict]`**
Sequenza interna:
1. `full_text_search(query)` → BM25 MongoDB, restituisce chunk con `score` MongoDB
2. `embed_text(query)` → trasforma la query in vettore
3. `search_similar(query_embedding)` → Milvus restituisce lista `{mongo_id, score_coseno}`
4. `get_chunks_by_ids(semantic_mongo_ids)` → recupera testo completo dei chunk Milvus
5. **Fusione:** usa un dizionario `{_id: chunk}` per deduplicare
   - Normalizza score BM25 (0-N → 0-1) dividendo per il massimo score
   - Score coseno è già 0-1
   - Se un chunk appare in entrambe le ricerche → somma gli score (può superare 1.0) → sale in cima
6. Ordina per `combined_score` decrescente
7. Restituisce i top `limit` risultati arricchiti con `bm25_score`, `semantic_score`, `combined_score`, `sources`

**Il campo `sources`** è una lista che può contenere `"bm25"`, `"semantic"` o entrambi. Un chunk con `["bm25", "semantic"]` è il più affidabile — è stato trovato da entrambi i sistemi indipendentemente.

---

### `search/reranker.py`

**Scopo:** filtra i risultati dell'hybrid search prima di passarli a Groq. Rimuove chunk che non contengono informazioni utili.

**`is_noise(text: str) → bool`**
Rileva tre tipi di rumore:
- Pattern file/estensioni ripetuti (`".b00, 1 = .v02"` — tipico di tabelle malformate estratte da PDF)
- Troppi URL (`https://...` ripetuti 3+ volte — link di riferimento, non contenuto)
- Ratio alfabetico < 40% — testo composto principalmente da numeri, simboli, codice senza spiegazioni

**`rerank(results, min_score, min_text_length) → list[dict]`**
Applica tre filtri in sequenza:
- `combined_score >= min_score` (default 0.5) — elimina chunk poco rilevanti
- `len(text.strip()) >= min_text_length` (default 100) — elimina chunk troppo corti
- `not is_noise(text)` — elimina pattern di rumore strutturale

---

## 6. LLM — Sintesi

### `llm/synthesis.py`

**Scopo:** invia i chunk filtrati a Groq e ottiene una risposta strutturata in italiano.

**`synthesize_from_chunks(query: str, chunks: list[dict]) → str`**
Costruisce il contesto formattando ogni chunk come:
```
--- [nome_file.pdf | pag. 12] ---
testo del chunk
```
Questo formato con il nome file esplicito nell'header fa sì che Groq citi il nome reale del file invece di "Documento 1, 2...".

Il prompt chiede a Groq di:
- Analizzare gli estratti in relazione alla query
- Per ogni attacco trovato: nome, categoria, come funziona, come difendersi
- Citare sempre la fonte usando il nome esatto del file come appare negli estratti
- Rispondere in italiano

`temperature=0.3` — bassa casualità per risposte consistenti e fattuali. `max_tokens=2048` — spazio sufficiente per risposte dettagliate.

---

## 7. Cache

### `cache/query_cache.py`

**Scopo:** evita di ripetere ricerche costose per query simili. Salva i risultati intermedi (chunk trovati + sintesi) e li restituisce immediatamente per query semanticamente equivalenti.

**Perché salvare i chunk intermedi invece della risposta finale?**
Se arriva un nuovo PDF, possiamo invalidare tutta la cache e ripartire. Se salvassimo solo la risposta finale, non potremmo aggiornare incrementalmente.

**`get_cache_collection()`**
Crea l'indice `expireAfterSeconds=60*60*24*30` su `created_at` — MongoDB elimina automaticamente i documenti più vecchi di 30 giorni. Non serve codice di pulizia manuale.

**`find_similar_query(query: str) → dict | None`**
Sequenza:
1. Genera l'embedding della query
2. Recupera tutte le query in cache (con embedding e risultato)
3. Calcola la similarità coseno tra la query corrente e ogni query cached
4. Se il miglior score >= `CACHE_SIMILARITY_THRESHOLD` (default 0.92) → restituisce il risultato cached
5. Altrimenti → restituisce `None`

**`_cosine_similarity(v1, v2) → float`**
Con embedding normalizzati (BGE-M3 usa `normalize_embeddings=True`) la similarità coseno è equivalente al prodotto scalare — somma dei prodotti elemento per elemento. Non serve dividere per le norme perché sono già 1.

**`save_to_cache(query, result) → None`**
Salva query + embedding + risultato. L'embedding viene ricalcolato qui (non passato come parametro) per semplicità dell'interfaccia.

**`invalidate_cache() → int`**
Elimina tutti i documenti dalla collection cache. Chiamata automaticamente da `ingestion.py` ogni volta che viene ingerito un nuovo PDF con successo. Restituisce il numero di query eliminate.

---

## 8. MinIO — Sorgente PDF remota

### `minio_client/client.py`

**Scopo:** connessione a MinIO e download PDF. Usato solo quando `PDF_SOURCE=minio`.

**`get_client() → Minio`**
Crea il client MinIO con le credenziali da `settings`. `secure=False` per HTTP, `True` per HTTPS.

**`list_pdfs() → list[str]`**
Lista tutti gli oggetti nel bucket con `recursive=True` e filtra per estensione `.pdf`. Restituisce i nomi degli oggetti (possono includere sottodirectory: `"folder/documento.pdf"`).

**`download_pdf(object_name, local_dir) → Path`**
Usa `fget_object()` che scarica direttamente su file invece di passare per la memoria. Usa `Path(object_name).name` per estrarre solo il nome del file (senza la struttura di directory del bucket).

**`download_all_pdfs(local_dir) → list[Path]`**
Scarica solo i PDF non ancora presenti in locale (controlla con `local_path.exists()`). Gestisce gli errori per singolo file — se un PDF fallisce, continua con gli altri.

---

### `minio_client/webhook_handler.py`

**Scopo:** processa gli eventi MinIO quando arriva un nuovo PDF nel bucket.

**`handle_minio_event(payload: dict) → dict`**
MinIO manda eventi in formato S3-compatible:
```json
{
  "Records": [{
    "s3": {
      "object": { "key": "nome_file.pdf" }
    }
  }]
}
```
La funzione estrae il nome del file da `Records[0].s3.object.key`, lo scarica con `download_pdf()` e avvia `ingest_pdf()`. Gestisce più record per evento (MinIO può aggregare notifiche).

---

## 9. API — FastAPI

### `api/main.py`

**Scopo:** punto di ingresso dell'applicazione FastAPI. Configura middleware, monta le routes e serve il frontend.

**CORSMiddleware** con `allow_origins=["*"]` — necessario per permettere al frontend (che gira sulla stessa porta ma potrebbe essere chiamato da browser con origini diverse) di fare richieste all'API.

**Ordine di montaggio routes:** le routes API vengono montate prima del frontend statico. Questo è importante perché `StaticFiles` cattura tutto il traffico — se montato prima delle routes API, le intercetterebbe.

**`app.mount("/", StaticFiles(directory="frontend", html=True))`** — serve `frontend/index.html` come default per tutte le richieste non catturate dalle routes API.

---

### `api/schemas.py`

**Scopo:** definisce i contratti di input/output dell'API usando Pydantic. FastAPI usa questi modelli per validare automaticamente le richieste e serializzare le risposte.

**`QueryRequest`**
- `query: str` — la domanda dell'utente
- `llm_synthesis: bool = True` — se True chiama Groq per la sintesi
- `limit: int = 10` — numero massimo di chunk da recuperare

**`QueryResponse`**
- `query` — echo della domanda
- `synthesis` — risposta Groq in italiano (None se `llm_synthesis=False`)
- `chunks_analyzed` — quanti chunk sono stati analizzati
- `from_cache` — True se il risultato viene dalla cache
- `chunks` — lista dei chunk selezionati con metadati

**`StatusResponse`**
Statistiche per il frontend: PDF totali, chunk, vettori, lingue, ultima ingestion, query in cache.

---

### `api/routes/query.py`

**Scopo:** gestisce `POST /api/query`. È il cuore dell'applicazione — orchestra cache, ricerca e sintesi.

**Flusso interno:**
1. `find_similar_query()` — controlla cache
2. Se cache hit → restituisce immediatamente con `from_cache=True`
3. `hybrid_search()` → ricerca ibrida
4. `rerank()` → filtraggio
5. Se `request.llm_synthesis` → `synthesize_from_chunks()` → Groq
6. `save_to_cache()` → salva per le prossime volte
7. Restituisce `QueryResponse`

---

### `api/routes/status.py`

**Scopo:** `GET /api/status`. Aggrega statistiche da MongoDB, Milvus e cache per il dashboard del frontend.

---

### `api/routes/ingest.py`

**Scopo:** `POST /api/ingest/all`. Chiamato dal pulsante "AVVIA INGESTION" nel frontend. Chiama `get_pdf_paths()` e `ingest_all()`.

---

### `api/routes/webhook.py`

**Scopo:** `POST /api/webhook/minio`. Riceve gli eventi MinIO e chiama `handle_minio_event()`. MinIO deve essere configurato per mandare notifiche a questo endpoint quando viene caricato un nuovo file nel bucket.

---

## 10. Frontend

### `frontend/index.html`

Struttura a due colonne:
- Colonna sinistra: textarea per la query, toggle LLM, select per il numero di chunk, pulsante ANALIZZA, area risultati
- Colonna destra: dashboard statistiche (PDF, chunk, vettori, lingue, cache), pulsante AVVIA INGESTION, log ingestion

### `frontend/style.css`

Tema terminal/industriale: sfondo quasi-nero (`#080b0f`), testo verde (`#00ff88`), accenti ambra (`#ffb800`). Font `Share Tech Mono` per il testo, `Syne` per i numeri delle statistiche. Effetti scanline e noise grain per l'estetica cyberpunk.

### `frontend/app.js`

**`fetchStatus()`** — chiamata ogni 15 secondi. Aggiorna il puntino di stato (verde = online, rosso = offline) e tutti i valori del dashboard.

**`renderMarkdown(text)`** — parser markdown minimale. Converte `## titoli` in elementi `md-h2`, `**bold**` in `md-bold`, `` `code` `` in `md-code`, `- lista` in elementi con `▸`.

**`renderChunks(chunks)`** — crea le card per ogni chunk con bordo ambra a sinistra, filename, pagina, score e testo completo.

**`runQuery()`** — chiama `POST /api/query`, gestisce loading state (disabilita pulsante, mostra animazione), renderizza sintesi + chunk, colora verde il badge "dalla cache".

**`runIngestion()`** — chiama `POST /api/ingest/all`, mostra log riga per riga con colori diversi per success/skip/error, aggiorna le statistiche al termine.

---

## 11. Come si incastrano i moduli

### Catena di dipendenze

```
api/routes/query.py
    ├── search/retriever.py
    │       ├── pipeline/storage.py      (full_text_search)
    │       ├── pipeline/vector_store.py (search_similar)
    │       └── pipeline/embedder.py     (embed_text)
    ├── search/reranker.py
    ├── llm/synthesis.py
    │       └── config/settings.py
    └── cache/query_cache.py
            └── pipeline/embedder.py     (embed_text)

api/routes/ingest.py
    ├── pipeline/pdf_source.py
    │       └── minio_client/client.py   (se PDF_SOURCE=minio)
    └── pipeline/ingestion.py
            ├── pipeline/extractor.py
            │       └── config/settings.py
            ├── pipeline/embedder.py
            ├── pipeline/storage.py
            ├── pipeline/vector_store.py
            └── cache/query_cache.py     (invalidate_cache)

api/routes/webhook.py
    └── minio_client/webhook_handler.py
            ├── minio_client/client.py
            └── pipeline/ingestion.py
```

### Flusso degli ID tra MongoDB e Milvus

```
ingestion.py
    │
    ├─▶ save_chunks(chunks)
    │       └─▶ MongoDB.insert_many()
    │               └─▶ restituisce [mongo_id_1, mongo_id_2, ...]
    │
    ├─▶ save_embeddings(mongo_ids, embeddings)
    │       └─▶ Milvus.insert({mongo_id, embedding})
    │               └─▶ restituisce [milvus_id_1, milvus_id_2, ...]
    │
    └─▶ update_milvus_id(mongo_id, milvus_id)   ← per ogni coppia
            └─▶ MongoDB.update_one({milvus_id: X})

retriever.py (fase di ricerca)
    │
    ├─▶ Milvus.search() → [{mongo_id, score}, ...]
    │
    └─▶ MongoDB.find({_id: {$in: mongo_ids}}) → chunk completi con testo
```

---

## 12. Passaggio da locale a produzione

### Modifiche al `.env` (zero modifiche al codice)

```bash
# Sviluppo
PDF_SOURCE=local
MILVUS_MODE=standalone
MILVUS_HOST=localhost
MONGODB_URL=mongodb://localhost:27017
MINIO_ENDPOINT=localhost:9000

# Produzione
PDF_SOURCE=minio
MILVUS_MODE=standalone
MILVUS_HOST=ip_server_milvus
MONGODB_URL=mongodb://ip_server_mongodb:27017
MINIO_ENDPOINT=ip_server_minio:9000
MINIO_ACCESS_KEY=chiave_reale
MINIO_SECRET_KEY=secret_reale
MINIO_BUCKET=nome_bucket_reale
```

### Avvio in produzione

```bash
# Avvia MongoDB e Milvus con Docker
docker compose up -d

# Avvia l'API come processo permanente
uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 2

# O con un process manager come supervisor
```

---

## 13. Operazioni di manutenzione

### Reset completo (MongoDB + Milvus)

```python
from pymongo import MongoClient
from pymilvus import MilvusClient

mongo = MongoClient("mongodb://localhost:27017")
mongo["cybersec_rag"]["documents"].drop()
mongo["cybersec_rag"]["query_cache"].drop()

milvus = MilvusClient(uri="http://localhost:19530")
milvus.drop_collection("cybersec_chunks")
```

### Avvia ingestion manuale

```bash
# Via API
curl -X POST http://localhost:8000/api/ingest/all \
  -H "Content-Type: application/json" -d '{}'

# Via script Python diretto
python3 -c "
import sys; sys.path.insert(0, '.')
from pipeline.pdf_source import get_pdf_paths
from pipeline.ingestion import ingest_all
ingest_all([str(p) for p in get_pdf_paths()])
"
```

### Forza re-ingestion di un PDF

```python
from pipeline.ingestion import ingest_pdf
ingest_pdf("data/pdfs/documento.pdf", force=True)
```

### Invalida manualmente la cache

```python
from cache.query_cache import invalidate_cache
invalidate_cache()
```

---

## 14. Schema della directory

```
cybersec-rag/
│
├── .env                          ← segreti e config ambiente (NON su git)
├── .gitignore                    ← esclude .env, .venv, data/pdfs, __pycache__
├── requirements.txt              ← dipendenze Python
├── docker-compose.yml            ← Milvus standalone + etcd + minio-milvus
│
├── config/
│   └── settings.py               ← TUTTI i parametri centralizzati
│                                    letti da .env via pydantic-settings
│
├── pipeline/                     ← FASE 1: lettura PDF e indicizzazione
│   ├── __init__.py
│   ├── pdf_source.py             ← router locale/MinIO → restituisce path PDF
│   ├── extractor.py              ← Docling: PDF → chunk strutturati
│   ├── embedder.py               ← BGE-M3: aggiunge embedding a ogni chunk
│   ├── storage.py                ← MongoDB: salva testo + metadati
│   ├── vector_store.py           ← Milvus: salva vettori, ricerca semantica
│   └── ingestion.py              ← orchestratore: chiama tutto in sequenza
│
├── search/                       ← FASE 2: ricerca ibrida
│   ├── __init__.py
│   ├── retriever.py              ← unisce BM25 (MongoDB) + semantic (Milvus)
│   └── reranker.py               ← filtra chunk rumorosi o irrilevanti
│
├── llm/                          ← FASE 2: sintesi risposta
│   ├── __init__.py
│   ├── local_model.py            ← Ollama (non più nel flusso principale)
│   └── synthesis.py              ← Groq: sintetizza chunk → risposta italiana
│
├── cache/                        ← ottimizzazione query ripetute
│   ├── __init__.py
│   └── query_cache.py            ← MongoDB: cerca/salva query per embedding
│                                    TTL automatico 30 giorni
│
├── minio_client/                 ← sorgente PDF remota (usata in produzione)
│   ├── __init__.py
│   ├── client.py                 ← connessione MinIO, download PDF
│   └── webhook_handler.py        ← processa eventi MinIO → avvia ingestion
│
├── api/                          ← REST API FastAPI
│   ├── __init__.py
│   ├── main.py                   ← app FastAPI, middleware CORS, routes, static
│   ├── schemas.py                ← Pydantic models request/response
│   └── routes/
│       ├── __init__.py
│       ├── query.py              ← POST /api/query
│       ├── status.py             ← GET  /api/status
│       ├── ingest.py             ← POST /api/ingest/all
│       └── webhook.py            ← POST /api/webhook/minio
│
├── frontend/                     ← interfaccia utente (servita da FastAPI)
│   ├── index.html                ← struttura HTML a due colonne
│   ├── style.css                 ← tema terminal/industriale
│   └── app.js                    ← logica: query, ingestion, status polling
│
├── data/
│   ├── pdfs/                     ← PDF locali da processare
│   └── milvus.db                 ← file Milvus Lite (solo se MILVUS_MODE=lite)
│
├── notebooks/                    ← esperimenti e test Docling
│
└── tests/
    ├── test_extractor.py
    ├── test_retriever.py
    └── test_minio.py
```

### Relazioni tra directory

```
.env
 └── letto da ──▶ config/settings.py
                        └── importato da ──▶ TUTTI i moduli

data/pdfs/
 └── letto da ──▶ pipeline/pdf_source.py
                        └── passato a ──▶ pipeline/extractor.py

pipeline/ ──▶ alimenta ──▶ MongoDB + Milvus
                                └── interrogati da ──▶ search/
                                                          └── risultati a ──▶ llm/
                                                                                └── risposta a ──▶ api/routes/query.py
                                                                                                        └── servita a ──▶ frontend/

minio_client/ ──▶ scarica PDF ──▶ data/pdfs/ ──▶ pipeline/
```
