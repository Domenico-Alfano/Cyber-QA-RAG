from fastapi import APIRouter
from api.schemas import IngestResponse
from pipeline.pdf_source import get_pdf_paths
from pipeline.ingestion import ingest_all

router = APIRouter()

@router.post("/ingest/all", response_model=list[IngestResponse])
async def ingest_all_endpoint():
    """
    Processa tutti i PDF in data/pdfs/.
    Chiamato dal frontend con il pulsante AVVIA INGESTION.
    """
    pdf_paths = get_pdf_paths()
    results = ingest_all([str(p) for p in pdf_paths])
    return results
