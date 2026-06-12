def build_rag_context(filename: str, chunks: list[dict]) -> str:
    """
    Format retrieved chunks into a prompt-ready context block.

    chunks: list of dicts with at least a 'content' key.
    """
    excerpts = "\n\n".join(
        f"[Chunk {i + 1}]\n{c['content']}" for i, c in enumerate(chunks)
    )
    return (
        f"Uploaded file: {filename}\n\n"
        f"Relevant excerpts:\n{excerpts}\n\n"
        "Instructions:\n"
        "- Use the excerpts when relevant.\n"
        "- If the answer is not present in the excerpts, say the uploaded file does not contain that information.\n"
        "- Do not invent file contents."
    )
