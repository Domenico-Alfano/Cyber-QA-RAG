from fastapi import APIRouter
from api.schemas import StatusResponse
from pipeline.storage import get_ingestion_stats
from pipeline.vector_store import get_collection_stats
from cache.query_cache import get_cache_stats

router = APIRouter()


@router.get("/status", response_model=StatusResponse)
async def status_endpoint():
    mongo_stats  = get_ingestion_stats()
    milvus_stats = get_collection_stats()
    cache_stats  = get_cache_stats()

    return StatusResponse(
        total_pdfs       = mongo_stats["total_pdfs"],
        total_chunks     = mongo_stats["total_chunks"],
        total_vectors    = milvus_stats["total_vectors"],
        languages        = mongo_stats["languages"],
        last_ingested_at = mongo_stats["last_ingested_at"],
        cached_queries   = cache_stats["cached_queries"],
    )