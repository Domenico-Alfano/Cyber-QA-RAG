import json
import logging
import requests
from config.settings import settings

logger = logging.getLogger(__name__)


def extract_attacks(chunks: list[dict]) -> list[dict]:
    """
    Passa i chunk filtrati a Ollama e chiede di estrarre
    attacchi e difese in formato JSON strutturato.

    Restituisce una lista di record, uno per ogni attacco trovato.
    Se Ollama non trova attacchi in un chunk, restituisce lista vuota
    per quel chunk — non crasha mai l'intera pipeline.
    """
    all_attacks = []

    for chunk in chunks:
        result = _extract_from_chunk(chunk)
        all_attacks.extend(result)

    # Deduplicazione per nome attacco
    seen = set()
    deduped = []
    for attack in all_attacks:
        key = attack.get("nome", "").lower().strip()
        if key and key not in seen:
            seen.add(key)
            deduped.append(attack)

    logger.info(f"[OLLAMA] {len(deduped)} attacchi unici estratti da {len(chunks)} chunk")
    return deduped


def _extract_from_chunk(chunk: dict) -> list[dict]:
    """
    Estrae attacchi da un singolo chunk tramite Ollama.
    Restituisce lista vuota se non trova nulla o in caso di errore.
    """
    prompt = _build_prompt(chunk["text"])

    try:
        response = requests.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model":  settings.OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0,       # 0 = deterministico, essenziale per JSON
                    "num_predict": 1024,    # max token generati
                }
            },
            timeout=300
        )
        response.raise_for_status()
        raw = response.json()["response"].strip()

        return _parse_response(raw, chunk)

    except requests.exceptions.Timeout:
        logger.warning(f"[OLLAMA] Timeout su chunk da {chunk['filename']} pag. {chunk['page_start']}")
        return []
    except Exception as e:
        logger.warning(f"[OLLAMA] Errore su chunk: {e}")
        return []


def _build_prompt(text: str) -> str:
    """
    Costruisce il prompt per Ollama.
    
    Istruzioni chiave:
    - Risposta SOLO in JSON, nessun testo extra
    - Lista vuota [] se non ci sono attacchi
    - Campi specifici per cybersecurity
    - temperature=0 + formato rigido = output prevedibile
    """
    return f"""You are a cybersecurity analyst. Analyze the text below and extract ALL cyberattacks or attack techniques mentioned.

Return ONLY a JSON array. No explanations, no markdown, no text before or after.
If no attacks are found, return an empty array: []

Each attack must have these fields:
{{
  "nome": "attack name",
  "categoria": "injection | ransomware | phishing | ddos | privilege_escalation | lateral_movement | persistence | defense_evasion | other",
  "come_funziona": "brief explanation max 2 sentences",
  "difese": ["defense 1", "defense 2"],
  "mitre_id": "T1xxx or null",
  "cve": "CVE-XXXX-XXXXX or null"
}}

Text to analyze:
{text}

JSON array:"""


def _parse_response(raw: str, chunk: dict) -> list[dict]:
    """
    Parsa la risposta JSON di Ollama.
    Aggiunge i metadati del chunk (fonte, pagina) a ogni record estratto.
    Gestisce i casi in cui Ollama aggiunge testo extra nonostante le istruzioni.
    """
    # Ollama a volte aggiunge testo prima o dopo il JSON
    # Proviamo a trovare il JSON array nella risposta
    start = raw.find("[")
    end   = raw.rfind("]") + 1

    if start == -1 or end == 0:
        logger.debug(f"[OLLAMA] Nessun JSON trovato nella risposta: {raw[:100]}")
        return []

    json_str = raw[start:end]

    try:
        attacks = json.loads(json_str)
    except json.JSONDecodeError as e:
        logger.warning(f"[OLLAMA] JSON non valido: {e} | raw: {json_str[:100]}")
        return []

    if not isinstance(attacks, list):
        return []

    # Aggiungi metadati fonte a ogni attacco
    for attack in attacks:
        attack["fonte"] = {
            "filename":   chunk["filename"],
            "page_start": chunk["page_start"],
            "page_end":   chunk["page_end"],
            "headings":   chunk["headings"],
        }

    return attacks
