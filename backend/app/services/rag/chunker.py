def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> list[str]:
    """
    Split text into overlapping character-based chunks.

    chunk_size: max chars per chunk.
    overlap: how many chars from the end of one chunk are repeated at the
             start of the next, so context is not lost at boundaries.
    """
    if not text.strip():
        return []

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        if chunk.strip():
            chunks.append(chunk)
        if end >= len(text):
            break
        # Move forward by (chunk_size - overlap) so the next chunk begins
        # overlap chars before where this one ended.
        start = end - overlap

    return chunks
