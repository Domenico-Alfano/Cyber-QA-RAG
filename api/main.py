import logging
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from api.routes import query, status, webhook, ingest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S"
)

app = FastAPI(
    title="CyberSec RAG",
    description="Sistema RAG per analisi di attacchi informatici da PDF",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(query.router,   prefix="/api")
app.include_router(status.router,  prefix="/api")
app.include_router(webhook.router, prefix="/api")
app.include_router(ingest.router,  prefix="/api")

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
