import re

def is_noise(text: str) -> bool:
    """
    Rileva chunk che sono rumore strutturale — non contengono
    informazioni utili per la cybersecurity.
    """
    text = text.strip()

    # Chunk composti principalmente da pattern file/estensioni
    # es: ".b00, 1 = .v02. .b00, 2 = .v06..."
    if len(re.findall(r'\.\w{2,4},\s*\d+\s*=', text)) > 3:
        return True

    # Chunk composti principalmente da URL
    if len(re.findall(r'https?://', text)) > 2:
        return True

    # Chunk con troppi caratteri non alfabetici (>60%)
    alpha_ratio = sum(c.isalpha() for c in text) / len(text) if text else 0
    if alpha_ratio < 0.4:
        return True

    return False


def rerank(results: list[dict], min_score: float = 0.5, min_text_length: int = 100) -> list[dict]:
    """
    Filtra e pulisce i risultati dell'hybrid search prima di passarli all'LLM.
    """
    filtered = [
        r for r in results
        if r["combined_score"] >= min_score
        and len(r["text"].strip()) >= min_text_length
        and not is_noise(r["text"])
    ]

    return filtered