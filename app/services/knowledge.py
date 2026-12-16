import hashlib, math, re
from pathlib import Path
from sqlalchemy.orm import Session
from app.config import settings
from app.models import KnowledgeDocument, KnowledgeChunk
from app.services.llm import get_embeddings

def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".csv", ".json", ".py", ".sql", ".log"}:
        return data.decode("utf-8", errors="replace")
    if ext == ".pdf":
        from pypdf import PdfReader
        import io
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if ext == ".docx":
        from docx import Document
        import io
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)
    raise ValueError("Unsupported file type. Use TXT, MD, CSV, JSON, PY, SQL, LOG, PDF or DOCX.")

def split_chunks(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    size, overlap = settings.chunk_size, min(settings.chunk_overlap, settings.chunk_size // 2)
    chunks, start = [], 0
    while start < len(clean):
        end = min(start + size, len(clean))
        if end < len(clean):
            boundary = clean.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


def ingest_document(db: Session, filename: str, content_type: str, data: bytes, user_id: int):
    text = extract_text(filename, data)
    chunks = split_chunks(text)

    if not chunks:
        raise ValueError("The document contains no extractable text.")

    digest = hashlib.sha256(data).hexdigest()

    existing = db.query(KnowledgeDocument).filter_by(
        content_hash=digest
    ).first()

    if existing:
        return existing, 0, True

    # Embeddings disabled: use lexical retrieval.
    vectors = [None] * len(chunks)

    doc = KnowledgeDocument(
        filename=filename[:255],
        content_type=content_type or "application/octet-stream",
        content_hash=digest,
        uploaded_by=user_id
    )

    try:
        db.add(doc)
        db.flush()

        for idx, chunk in enumerate(chunks):
            db.add(
                KnowledgeChunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    text=chunk,
                    embedding=vectors[idx]
                )
            )

        db.commit()
        db.refresh(doc)

    except Exception:
        db.rollback()
        raise

    return doc, len(chunks), False


def _cosine(a, b):
    dot = sum(x*y for x, y in zip(a, b))
    na = math.sqrt(sum(x*x for x in a)); nb = math.sqrt(sum(y*y for y in b))
    return dot / (na*nb) if na and nb else 0.0

def retrieve(db: Session, query: str, limit: int = 5):
    rows = db.query(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument).all()
    if not rows:
        return []
    query_vec = None
    embeddings = get_embeddings()
    if embeddings and any(chunk.embedding for chunk, _ in rows):
        query_vec = embeddings.embed_query(query)
    terms = set(re.findall(r"[a-zA-Z0-9_]{3,}", query.lower()))
    ranked = []
    for chunk, doc in rows:
        if query_vec and chunk.embedding:
            score = _cosine(query_vec, chunk.embedding)
        else:
            words = set(re.findall(r"[a-zA-Z0-9_]{3,}", chunk.text.lower()))
            score = len(terms & words) / max(1, len(terms))
        if score > 0:
            ranked.append((score, chunk, doc))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return [{"text": c.text, "document": d.filename, "chunk": c.chunk_index, "score": round(s, 4)} for s,c,d in ranked[:limit]]
