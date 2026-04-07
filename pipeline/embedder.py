from sentence_transformers import SentenceTransformer
from langdetect import detect, LangDetectException
from config.settings import settings

_model = SentenceTransformer(settings.EMBEDDING_MODEL)

def embed_text(text: str) -> list[float]:
    """
    Trasforma una stringa in un vettore di embedding.
    BGE-M3 produce vettori da 1024 dimensioni. Il parametro
    normalize_embeddings=True è importante: normalizza il vettore
    in modo che la sua norma sia sempre 1.
    Questo rende il calcolo della similarità coseno equivalente
    a un semplice prodotto scalare, più veloce e numericamente stabile.
    """
    vector = _model.encode(text, normalize_embeddings=True)
    return vector.tolist() #converte numpy in lista e restituisce

def embed_chunks(chunks: list[dict]) -> list[dict]:
    """
    Funzione principale del modulo.
    Prende la lista di chunk prodotta da extractor.py,
    aggiunge il campo 'language' e il campo 'embedding' a ciascuno,
    e restituisce la lista arricchita.
    
    Modifica i chunk in-place per efficienza — non crea copie.
    """
    for chunk in chunks:       
        # Genera l'embedding — questa è l'operazione più lenta,
        # ~10-50ms per chunk su CPU a seconda della lunghezza del testo
        chunk["embedding"] = embed_text(chunk["text"])
    return chunks    