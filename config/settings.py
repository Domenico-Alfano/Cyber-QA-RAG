from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional

import os ###PROVA OFF-LINE
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"

# Calcolato una volta sola al momento dell'import.
# Path(__file__) è il path assoluto di questo file (settings.py),
# .parent è config/, .parent.parent è cybersec-rag/
PROJECT_ROOT = Path(__file__).parent.parent

class Settings(BaseSettings):

    # ─── MongoDB ───────────────────────────────────────
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB: str = "cybersec_rag"
    MONGODB_COLLECTION_DOCS: str = "documents"
    MONGODB_COLLECTION_CACHE: str = "query_cache"

    # ─── Milvus ────────────────────────────────────────
    MILVUS_MODE: str = "standalone"           # "lite" per sviluppo, "standalone" per produzione
    MILVUS_LITE_PATH: str = str(PROJECT_ROOT / "data" / "milvus.db")  # solo per lite
    MILVUS_HOST: str = "localhost"      # solo per standalone
    MILVUS_PORT: int = 19530            # solo per standalone
    MILVUS_COLLECTION: str = "cybersec_chunks"
    EMBEDDING_DIM: int = 1024           # dimensione vettori BGE-M3

    # ─── MinIO ─────────────────────────────────────────
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = ""
    MINIO_SECURE: bool = False

    # ─── Sorgente PDF ──────────────────────────────────
    PDF_SOURCE: str = "local"
    LOCAL_PDF_DIR: str = str(PROJECT_ROOT / "data" / "pdfs")  # path assoluto

    # ─── Docling ───────────────────────────────────────
    DOCLING_TABLE_MODE: str = "accurate"
    DOCLING_DO_OCR: bool = False

    # ─── Embedding ─────────────────────────────────────
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_LANGUAGES: list = ["it", "en"]

    # ─── Chunking ──────────────────────────────────────
    CHUNK_MAX_TOKENS: int = 256
    CHUNK_TOKENIZER: str = "BAAI/bge-m3"

    # ─── Ollama ────────────────────────────────────────
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1:8b-instruct-q4_K_M"

    # ─── LLM cloud (opzionale) ─────────────────────────
    LLM_PROVIDER: Optional[str] = "groq"
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: Optional[str] = "llama-3.1-8b-instant"

    # ─── API ───────────────────────────────────────────
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000

    # ─── Cache ─────────────────────────────────────────
    CACHE_SIMILARITY_THRESHOLD: float = 0.92
    CACHE_ENABLED: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
