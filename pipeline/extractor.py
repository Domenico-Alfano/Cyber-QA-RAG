from pathlib import Path
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.chunking import HybridChunker
from docling_core.types.doc import ContentLayer, DocItemLabel
from config.settings import settings
from langdetect import detect, LangDetectException

def detect_document_language(text: str) -> str:
    """
    Rileva la lingua sull'intero testo del documento.
    Molto più affidabile che farlo su singoli chunk tecnici,
    perché ha abbastanza contesto per una decisione corretta.
    Usa i primi 2000 caratteri — sufficienti per langdetect
    e più veloci da processare rispetto al testo intero.
    """
    try:
        return detect(text[:2000])
    except LangDetectException:
        return "unknown"


def build_converter() -> DocumentConverter:
    """
    Costruisce il converter Docling con le opzioni definite in settings.
    TableFormerMode.ACCURATE è più lento ma essenziale per tabelle CVE/vulnerability.
    """
    options = PdfPipelineOptions()
    options.do_ocr = settings.DOCLING_DO_OCR
    options.do_table_structure = True
    options.table_structure_options.mode = (
        TableFormerMode.ACCURATE
        if settings.DOCLING_TABLE_MODE == "accurate"
        else TableFormerMode.FAST
    )
    options.table_structure_options.do_cell_matching = True

    return DocumentConverter(
        format_options={"pdf": PdfFormatOption(pipeline_options=options)}
    )


def build_chunker() -> HybridChunker:
    """
    Costruisce l'HybridChunker escludendo il rumore (footer, header, footnote).
    BAAI/bge-m3 come tokenizer garantisce compatibilità con il modello di embedding.
    """
    return HybridChunker(
        max_tokens=settings.CHUNK_MAX_TOKENS,
        merge_peers=True,
        tokenizer=settings.CHUNK_TOKENIZER,
        excluded_content_layers={ContentLayer.FURNITURE},
        excluded_labels={
            DocItemLabel.PAGE_HEADER,
            DocItemLabel.PAGE_FOOTER,
            DocItemLabel.FOOTNOTE,
            DocItemLabel.CAPTION,
        }
    )


def extract_chunks(pdf_path: str) -> list[dict]:
    """
    Funzione principale del modulo.
    Prende il path di un PDF e restituisce una lista di chunk strutturati.
    
    Ogni chunk è un dizionario con:
    - text: il testo del chunk, pronto per embedding e Ollama
    - headings: la sezione di appartenenza (es. ["High Vulnerabilities"])
    - page_start / page_end: pagine coperte dal chunk
    - labels: tipi di elementi presenti (TEXT, TABLE, LIST_ITEM...)
    - has_table: True se il chunk contiene almeno una tabella
    - filename: nome del PDF di origine
    - language: "it" o "en" (rilevato automaticamente in futuro)
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF non trovato: {pdf_path}")

    # Conversione
    converter = build_converter()
    result = converter.convert(str(path))
    
    full_text = result.document.export_to_markdown(
    included_content_layers={ContentLayer.BODY}
    )
    doc_language = detect_document_language(full_text)

    # Chunking
    chunker = build_chunker()
    chunks = list(chunker.chunk(result.document))

    # Costruzione lista dizionari
    structured_chunks = []
    for chunk in chunks:

        # Estrai le pagine coperte dal chunk
        pages = [
            item.prov[0].page_no
            for item in chunk.meta.doc_items
            if item.prov
        ]

        # Estrai i label degli elementi nel chunk
        labels = list({item.label.value for item in chunk.meta.doc_items})

        structured_chunks.append({
            "text":       chunk.text,
            "headings":   chunk.meta.headings or [],
            "page_start": min(pages) if pages else None,
            "page_end":   max(pages) if pages else None,
            "labels":     labels,
            "has_table":  any("table" in l.lower() for l in labels),
            "filename":   path.name,
            "language":   doc_language,  
        })

    return structured_chunks