from fastapi import APIRouter, Request
from minio_client.webhook_handler import handle_minio_event
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/webhook/minio")
async def minio_webhook(request: Request):
    payload = await request.json()
    logger.info(f"[WEBHOOK] Evento ricevuto da MinIO")
    result = handle_minio_event(payload)
    return result
