"""Unit tests for RAG v1 and v2: chunker, keyword retriever, context builder, embeddings, vector retriever."""

from unittest.mock import MagicMock, patch

import pytest

from app.services.rag.chunker import chunk_text
from app.services.rag.context_builder import build_rag_context
from app.services.rag.keyword_retriever import retrieve_relevant_chunks, score_chunk


# ── chunk_text ────────────────────────────────────────────────────────────────


def test_chunk_text_splits_into_multiple_chunks() -> None:
    # 3 000 chars > one chunk_size of 1200, so we expect more than one chunk
    text = "a" * 3000
    chunks = chunk_text(text)
    assert len(chunks) > 1


def test_chunk_text_each_chunk_within_size_limit() -> None:
    text = "word " * 600  # 3000 chars
    chunks = chunk_text(text, chunk_size=1200, overlap=200)
    for chunk in chunks:
        assert len(chunk) <= 1200


def test_chunk_text_overlap_preserved() -> None:
    # With chunk_size=10 and overlap=4, the second chunk should start 6 chars
    # after the first chunk started, so chars 6-9 should appear in both.
    text = "0123456789abcdefghij"
    chunks = chunk_text(text, chunk_size=10, overlap=4)
    assert len(chunks) >= 2
    # Last 4 chars of chunk 0 must appear at the start of chunk 1
    overlap_section = chunks[0][-4:]
    assert chunks[1].startswith(overlap_section)


def test_chunk_text_empty_string_returns_empty_list() -> None:
    assert chunk_text("") == []


def test_chunk_text_whitespace_only_returns_empty_list() -> None:
    assert chunk_text("   \n\t  ") == []


def test_chunk_text_short_text_is_single_chunk() -> None:
    text = "Hello world"
    chunks = chunk_text(text)
    assert chunks == [text]


# ── score_chunk / retrieve_relevant_chunks ────────────────────────────────────


def test_score_chunk_matching_words_give_nonzero_score() -> None:
    score = score_chunk("python functions", "Python has many useful functions for developers.")
    assert score > 0.0


def test_score_chunk_no_matching_words_gives_zero() -> None:
    score = score_chunk("elephant safari", "The quick brown fox jumps over the lazy dog.")
    assert score == 0.0


def test_retrieve_relevant_chunks_ranks_best_first() -> None:
    chunks = [
        {"id": "a", "content": "The cat sat on the mat."},
        {"id": "b", "content": "Python decorators wrap functions elegantly."},
        {"id": "c", "content": "Functions in Python are first-class objects."},
    ]
    results = retrieve_relevant_chunks("python functions", chunks, top_k=2)
    # Both Python-related chunks should rank above the cat chunk
    result_ids = [r["id"] for r in results]
    assert "a" not in result_ids or result_ids.index("a") > 0


def test_retrieve_relevant_chunks_fallback_when_no_score() -> None:
    """When no chunk scores > 0, the first top_k chunks should be returned."""
    chunks = [
        {"id": "1", "content": "banana mango papaya"},
        {"id": "2", "content": "strawberry blueberry"},
        {"id": "3", "content": "kiwi watermelon"},
    ]
    results = retrieve_relevant_chunks("quantum physics relativity", chunks, top_k=2)
    assert len(results) == 2
    assert results[0]["id"] == "1"
    assert results[1]["id"] == "2"


def test_retrieve_relevant_chunks_respects_top_k() -> None:
    chunks = [{"id": str(i), "content": f"python chunk {i}"} for i in range(10)]
    results = retrieve_relevant_chunks("python", chunks, top_k=3)
    assert len(results) == 3


# ── build_rag_context ─────────────────────────────────────────────────────────


def test_build_rag_context_includes_filename() -> None:
    chunks = [{"content": "Hello from chunk one."}]
    result = build_rag_context("notes.txt", chunks)
    assert "notes.txt" in result


def test_build_rag_context_includes_chunk_content() -> None:
    chunks = [{"content": "Secret project codename Alpha."}]
    result = build_rag_context("doc.txt", chunks)
    assert "Secret project codename Alpha." in result


def test_build_rag_context_numbers_chunks() -> None:
    chunks = [{"content": "first"}, {"content": "second"}]
    result = build_rag_context("file.txt", chunks)
    assert "[Chunk 1]" in result
    assert "[Chunk 2]" in result


def test_build_rag_context_includes_instructions() -> None:
    chunks = [{"content": "some text"}]
    result = build_rag_context("any.txt", chunks)
    assert "Do not invent file contents" in result


# ── embeddings ────────────────────────────────────────────────────────────────


def test_generate_embedding_raises_when_no_api_key() -> None:
    from app.services.rag.embeddings import generate_embedding

    with patch("app.services.rag.embeddings.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            generate_embedding("test query")


def test_generate_embedding_calls_langchain_embedder() -> None:
    from app.services.rag.embeddings import generate_embedding

    fake_vector = [0.1] * 3072

    with (
        patch("app.services.rag.embeddings.settings") as mock_settings,
        patch("app.services.rag.embeddings.GoogleGenerativeAIEmbeddings") as mock_cls,
    ):
        mock_settings.GEMINI_API_KEY = "fake-key"
        mock_settings.GEMINI_EMBEDDING_MODEL = "models/gemini-embedding-001"
        instance = MagicMock()
        instance.embed_query.return_value = fake_vector
        mock_cls.return_value = instance

        result = generate_embedding("hello world")

    assert result == fake_vector
    mock_cls.assert_called_once_with(
        model="models/gemini-embedding-001",
        google_api_key="fake-key",
    )


# ── vector retriever ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_retrieve_semantic_chunks_falls_back_to_keyword_when_embedding_fails() -> None:
    from app.services.rag.vector_retriever import retrieve_semantic_chunks

    chunks = [
        {"id": "1", "content": "python functions are useful"},
        {"id": "2", "content": "banana and mango are fruits"},
    ]

    with patch(
        "app.services.rag.vector_retriever.generate_embedding",
        side_effect=ValueError("GEMINI_API_KEY is not configured"),
    ):
        result, mode = await retrieve_semantic_chunks(
            user_id="user-1",
            query="python",
            chunks=chunks,
            file_id="file-1",
            top_k=2,
        )

    assert mode == "keyword"
    assert len(result) > 0
    assert result[0]["id"] == "1"


@pytest.mark.asyncio
async def test_retrieve_semantic_chunks_falls_back_when_rpc_returns_empty() -> None:
    from app.services.rag.vector_retriever import retrieve_semantic_chunks

    chunks = [{"id": "1", "content": "hello world python"}]
    fake_vector = [0.0] * 3072

    mock_result = MagicMock()
    mock_result.data = []

    mock_client = MagicMock()
    mock_client.rpc.return_value.execute.return_value = mock_result

    with (
        patch("app.services.rag.vector_retriever.generate_embedding", return_value=fake_vector),
        patch("app.services.rag.vector_retriever.get_supabase_client", return_value=mock_client),
    ):
        result, mode = await retrieve_semantic_chunks(
            user_id="user-1",
            query="python",
            chunks=chunks,
            top_k=1,
        )

    assert mode == "keyword"
    assert len(result) == 1


@pytest.mark.asyncio
async def test_retrieve_semantic_chunks_returns_vector_mode_on_success() -> None:
    from app.services.rag.vector_retriever import retrieve_semantic_chunks

    chunks = [{"id": "1", "content": "fallback chunk"}]
    fake_vector = [0.1] * 3072
    vector_rows = [{"id": "v1", "content": "semantic result", "chunk_index": 0}]

    mock_result = MagicMock()
    mock_result.data = vector_rows

    mock_client = MagicMock()
    mock_client.rpc.return_value.execute.return_value = mock_result

    with (
        patch("app.services.rag.vector_retriever.generate_embedding", return_value=fake_vector),
        patch("app.services.rag.vector_retriever.get_supabase_client", return_value=mock_client),
    ):
        result, mode = await retrieve_semantic_chunks(
            user_id="user-1",
            query="semantic query",
            chunks=chunks,
            top_k=4,
        )

    assert mode == "vector"
    assert result == vector_rows
