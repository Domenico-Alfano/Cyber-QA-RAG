from fastapi import APIRouter, HTTPException
from api.schemas import QueryRequest, QueryResponse
from search.retriever import hybrid_search
from search.reranker import rerank
from llm.synthesis import synthesize_from_chunks
from cache.query_cache import find_similar_query, save_to_cache
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(request: QueryRequest):
    try:
        logger.info(f"[QUERY] '{request.query}'")

        # 1. Controlla la cache
        cached = find_similar_query(request.query)
        if cached:
            return QueryResponse(
                query      = request.query,
                synthesis  = cached.get("synthesis"),
                chunks_analyzed = cached.get("chunks_analyzed", 0),
                from_cache = True,
                chunks     = cached.get("chunks", [])
            )

        # 2. Ricerca
        results = hybrid_search(request.query, limit=request.limit)
        cleaned = rerank(results, min_score=0.5, min_text_length=100)

        if not cleaned:
            return QueryResponse(
                query     = request.query,
                synthesis = "Nessun documento rilevante trovato per questa query.",
                chunks_analyzed = 0
            )

        # 3. Sintesi con Groq
        synthesis = None
        if request.llm_synthesis:
            synthesis = synthesize_from_chunks(request.query, cleaned)

        # 4. Prepara il risultato
        result = {
            "synthesis":       synthesis,
            "chunks_analyzed": len(cleaned),
            "chunks":          cleaned
        }

        # 5. Salva in cache
        save_to_cache(request.query, result)

        return QueryResponse(
            query           = request.query,
            synthesis       = synthesis,
            chunks_analyzed = len(cleaned),
            from_cache      = False,
            chunks          = cleaned
        )

    except Exception as e:
        logger.error(f"[QUERY] Errore: {e}")
        raise HTTPException(status_code=500, detail=str(e))