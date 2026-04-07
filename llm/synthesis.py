import logging
from groq import Groq
from config.settings import settings

logger = logging.getLogger(__name__)


def synthesize_from_chunks(query: str, chunks: list[dict]) -> str:
    if not chunks:
        return "Nessun documento rilevante trovato per questa query."

    if not settings.LLM_API_KEY:
        logger.warning("[GROQ] API key non configurata.")
        return "Sintesi LLM non disponibile — API key non configurata."

    client = Groq(api_key=settings.LLM_API_KEY)

    context = ""
    for chunk in chunks:
        context += f"""
--- [{chunk['filename']} | pag. {chunk['page_start']}] ---
{chunk['text']}
"""

    try:
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "Sei un esperto di cybersecurity. Rispondi sempre in italiano in modo chiaro e professionale."
                },
                {
                    "role": "user",
                    "content": f"""L'utente ha fatto questa domanda:
"{query}"

Analizza i seguenti estratti da documenti tecnici di cybersecurity e fornisci una risposta strutturata.

Per ogni attacco o tecnica trovata indica:
- Nome e categoria
- Come funziona
- Come difendersi
- Fonte: usa il nome esatto del file e la pagina come indicato negli estratti tra parentesi quadre

Se la domanda non riguarda attacchi specifici ma strategie di difesa,
rispondi direttamente con le informazioni rilevanti trovate nei documenti.

Estratti:
{context}"""
                }
            ],
            max_tokens=2048,
            temperature=0.3,
        )
        return response.choices[0].message.content

    except Exception as e:
        logger.error(f"[GROQ] Errore: {e}")
        return f"Errore durante la sintesi: {str(e)}"
