# Skill: RAG Pipeline — Document Upload, Chunking, Embedding, Retrieval

Reference guide for implementing retrieval-augmented generation in Devtalk AI.

## Overview

The RAG pipeline has four stages:

```
Upload → Chunk → Embed → Store
                              ↓
Query → Embed Query → Vector Search → Augment Prompt → LLM
```

## Stage 1: Document Ingestion

### Upload Endpoint

```python
# app/api/documents.py
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from app.api.deps import get_current_user
from app.services.document import DocumentService
import magic  # python-magic for MIME detection

router = APIRouter()

ALLOWED_MIME_TYPES = {"application/pdf", "text/plain", "text/markdown"}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

@router.post("/")
async def upload_document(
    file: UploadFile = File(...),
    chat_id: str | None = None,
    current_user: AuthUser = Depends(get_current_user),
):
    contents = await file.read()

    # Server-side validation — never trust client-supplied MIME type
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 10 MB)")

    detected_mime = magic.from_buffer(contents, mime=True)
    if detected_mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported file type: {detected_mime}")

    return await DocumentService.ingest(
        user_id=current_user.id,
        chat_id=chat_id,
        filename=file.filename or "untitled",
        contents=contents,
        mime_type=detected_mime,
    )
```

### Ingestion Service

```python
# app/services/document.py
from app.db.client import get_supabase
from app.agent.chunker import chunk_document
from app.agent.embedder import embed_chunks
from app.config import settings
import uuid

class DocumentService:
    @staticmethod
    async def ingest(user_id: str, chat_id: str | None, filename: str, contents: bytes, mime_type: str):
        client = get_supabase()
        document_id = str(uuid.uuid4())

        # 1. Store raw file in Supabase Storage
        storage_path = f"documents/{user_id}/{document_id}/{filename}"
        client.storage.from_("documents").upload(storage_path, contents, {"content-type": mime_type})

        # 2. Insert document record
        doc_result = client.table("documents").insert({
            "id": document_id,
            "user_id": user_id,
            "chat_id": chat_id,
            "filename": filename,
            "storage_path": storage_path,
            "mime_type": mime_type,
            "size_bytes": len(contents),
        }).execute()

        # 3. Extract text, chunk, embed, store
        text = extract_text(contents, mime_type)
        chunks = chunk_document(text)
        embeddings = await embed_chunks(chunks)

        chunk_rows = [
            {
                "document_id": document_id,
                "content": chunk,
                "embedding": embedding,
                "chunk_index": i,
            }
            for i, (chunk, embedding) in enumerate(zip(chunks, embeddings))
        ]
        client.table("document_chunks").insert(chunk_rows).execute()

        return doc_result.data[0]
```

## Stage 2: Chunking

```python
# app/agent/chunker.py
from langchain_text_splitters import RecursiveCharacterTextSplitter

def chunk_document(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ".", " ", ""],
    )
    return splitter.split_text(text)
```

**Chunk size guidance:**
- 500–1000 chars: good for precise retrieval (code, structured data)
- 1000–2000 chars: good for prose (documentation, articles)
- Overlap of 10–20% prevents context loss at chunk boundaries

## Stage 3: Embedding

```python
# app/agent/embedder.py
from anthropic import AsyncAnthropic
from app.config import settings

client = AsyncAnthropic(api_key=settings.anthropic_api_key)

async def embed_chunks(chunks: list[str]) -> list[list[float]]:
    # Batch in groups of 100 to avoid rate limits
    embeddings = []
    for i in range(0, len(chunks), 100):
        batch = chunks[i:i+100]
        response = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1,
            # Use embedding endpoint when available, or fall back to OpenAI text-embedding-3-small
        )
        # Note: Use an embedding model explicitly. Example with OpenAI:
        # response = openai_client.embeddings.create(model="text-embedding-3-small", input=batch)
        # embeddings.extend([e.embedding for e in response.data])
    return embeddings
```

Use `text-embedding-3-small` (OpenAI) or `voyage-code-2` (Voyage AI, better for code) for embeddings. Store dimension in `.env`: `EMBEDDING_DIM=1536`.

## Stage 4: Vector Search (Retrieval)

```python
# app/services/retrieval.py
from app.db.client import get_supabase

async def retrieve_relevant_chunks(
    query_embedding: list[float],
    user_id: str,
    chat_id: str | None = None,
    top_k: int = 5,
) -> list[str]:
    client = get_supabase()

    # Use Supabase pgvector RPC for similarity search
    result = client.rpc("match_document_chunks", {
        "query_embedding": query_embedding,
        "user_id": user_id,
        "chat_id": chat_id,
        "match_count": top_k,
    }).execute()

    return [row["content"] for row in result.data]
```

Corresponding SQL function (add to a migration):

```sql
CREATE OR REPLACE FUNCTION match_document_chunks(
  query_embedding VECTOR(1536),
  user_id UUID,
  chat_id UUID DEFAULT NULL,
  match_count INTEGER DEFAULT 5
)
RETURNS TABLE (id UUID, content TEXT, similarity FLOAT)
LANGUAGE sql STABLE AS $$
  SELECT
    dc.id,
    dc.content,
    1 - (dc.embedding <=> query_embedding) AS similarity
  FROM document_chunks dc
  JOIN documents d ON d.id = dc.document_id
  WHERE d.user_id = match_document_chunks.user_id
    AND (match_document_chunks.chat_id IS NULL OR d.chat_id = match_document_chunks.chat_id)
  ORDER BY dc.embedding <=> query_embedding
  LIMIT match_count;
$$;
```

## LangGraph Integration

Add a `rag_retrieval` node to the agent graph:

```python
async def rag_retrieval(state: AgentState) -> dict:
    if not state.get("has_documents"):
        return {}
    query_embedding = await embed_chunks([state["user_message"]])
    chunks = await retrieve_relevant_chunks(
        query_embedding=query_embedding[0],
        user_id=state["user_id"],
        chat_id=state["chat_id"],
    )
    context = "\n\n---\n\n".join(chunks)
    return {"retrieved_context": context}
```

In `call_llm`, inject retrieved context into the system prompt:

```python
async def call_llm(state: AgentState) -> dict:
    context = state.get("retrieved_context", "")
    system = SYSTEM_PROMPT
    if context:
        system += f"\n\nRelevant document context:\n{context}"
    ...
```

## Text Extraction

```python
# app/agent/extractor.py
import pypdf
from io import BytesIO

def extract_text(contents: bytes, mime_type: str) -> str:
    if mime_type == "application/pdf":
        reader = pypdf.PdfReader(BytesIO(contents))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    elif mime_type in ("text/plain", "text/markdown"):
        return contents.decode("utf-8", errors="replace")
    raise ValueError(f"Unsupported MIME type: {mime_type}")
```

## Dependencies to Add

```
# requirements.txt additions for RAG
pypdf>=4.0
python-magic>=0.4.27
langchain-text-splitters>=0.2
openai>=1.0          # for embeddings (text-embedding-3-small)
# or: voyageai>=0.2  # for voyage-code-2
```

## Performance Notes

- Index `document_chunks.embedding` with `ivfflat` or `hnsw` for large corpora.
- For corpora > 100k chunks, switch to `hnsw` (`pgvector` >= 0.5.0).
- Cache embeddings of repeated queries in Redis (Phase 3+).
- Run ingestion as a background task (FastAPI `BackgroundTasks`) — don't block the upload response.