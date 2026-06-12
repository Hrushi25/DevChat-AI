def score_chunk(query: str, chunk: str) -> float:
    """
    Score how relevant a chunk is to the query using keyword overlap.

    Words of 2 chars or fewer are ignored (stop words like 'is', 'a', 'an').
    Score = fraction of unique query words found anywhere in the chunk.
    """
    query_words = {w for w in query.lower().split() if len(w) > 2}
    if not query_words:
        return 0.0
    chunk_lower = chunk.lower()
    matched = sum(1 for w in query_words if w in chunk_lower)
    return matched / len(query_words)


def retrieve_relevant_chunks(
    query: str,
    chunks: list[dict],
    top_k: int = 4,
) -> list[dict]:
    """
    Return the top_k most relevant chunks for the query.

    Each dict in chunks must have a 'content' key.
    If no chunk scores above 0, the first top_k chunks are returned as a
    fallback so the model always has some context.
    """
    scored = [(score_chunk(query, c["content"]), c) for c in chunks]
    scored.sort(key=lambda x: x[0], reverse=True)

    # Fallback: if everything scored 0, just return the first chunks
    if all(s == 0.0 for s, _ in scored):
        return chunks[:top_k]

    return [c for _, c in scored[:top_k]]
