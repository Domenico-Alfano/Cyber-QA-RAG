from pydantic import BaseModel
from typing import Optional


class QueryRequest(BaseModel):
    query: str
    llm_synthesis: bool = True      # ora è sempre True di default — Groq è il flusso principale
    limit: int = 10


class IngestRequest(BaseModel):
    filename: str
    force: bool = False


class QueryResponse(BaseModel):
    query: str
    synthesis: Optional[str] = None
    chunks_analyzed: int = 0
    from_cache: bool = False


class IngestResponse(BaseModel):
    status: str
    filename: str
    chunks: Optional[int] = None
    reason: Optional[str] = None


class StatusResponse(BaseModel):
    total_pdfs: int
    total_chunks: int
    total_vectors: int
    languages: list[str]
    last_ingested_at: Optional[str] = None

class QueryResponse(BaseModel):
    query: str
    synthesis: Optional[str] = None
    chunks_analyzed: int = 0
    from_cache: bool = False
    chunks: list[dict] = []          # chunk selezionati con testo e metadati

class StatusResponse(BaseModel):
    total_pdfs: int
    total_chunks: int
    total_vectors: int
    languages: list[str]
    last_ingested_at: Optional[str] = None
    cached_queries: int = 0