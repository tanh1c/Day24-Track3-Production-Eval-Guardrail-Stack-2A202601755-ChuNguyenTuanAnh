from __future__ import annotations

"""Day 18 lineage: document loading and hierarchical chunking."""

import glob
import os
import re
from dataclasses import dataclass, field

from config import DATA_DIR, HIERARCHICAL_CHILD_SIZE, HIERARCHICAL_PARENT_SIZE, SEMANTIC_THRESHOLD


@dataclass
class Chunk:
    text: str
    metadata: dict = field(default_factory=dict)
    parent_id: str | None = None


def load_documents(data_dir: str = DATA_DIR) -> list[dict]:
    """Load policy Markdown; optional PDFs are enabled with LAB24_INCLUDE_PDFS=1."""
    docs: list[dict] = []
    for path in sorted(glob.glob(os.path.join(data_dir, "*.md"))):
        with open(path, encoding="utf-8") as file_obj:
            docs.append({"text": file_obj.read(), "metadata": {"source": os.path.basename(path)}})
    if os.getenv("LAB24_INCLUDE_PDFS", "0") == "1":
        try:
            from pypdf import PdfReader
            for path in sorted(glob.glob(os.path.join(data_dir, "*.pdf"))):
                reader = PdfReader(path)
                text = "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
                if text:
                    docs.append({"text": text, "metadata": {"source": os.path.basename(path)}})
        except Exception as exc:
            print(f"  ⚠️ PDF loading skipped: {exc}")
    return docs


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n{2,}", text.strip()) if part.strip()]


def _split_oversized(text: str, max_size: int) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_size:
        return [text]
    pieces, current = [], ""
    for word in text.split():
        if current and len(current) + len(word) + 1 > max_size:
            pieces.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        pieces.append(current)
    return pieces


def _pack(units: list[str], max_size: int) -> list[str]:
    expanded = [piece for unit in units for piece in _split_oversized(unit, max_size)]
    packed, current = [], ""
    for unit in expanded:
        separator = "\n\n" if current else ""
        if current and len(current) + len(separator) + len(unit) > max_size:
            packed.append(current)
            current = unit
        else:
            current = f"{current}{separator}{unit}" if current else unit
    if current:
        packed.append(current)
    return packed


def chunk_basic(text: str, chunk_size: int = 500, metadata: dict | None = None) -> list[Chunk]:
    metadata = metadata or {}
    return [Chunk(piece, {**metadata, "strategy": "basic", "chunk_index": i}) for i, piece in enumerate(_pack(text.split("\n\n"), chunk_size))]


def chunk_semantic(text: str, threshold: float = SEMANTIC_THRESHOLD, metadata: dict | None = None) -> list[Chunk]:
    """Semantic chunking when sentence-transformers is available; deterministic fallback otherwise."""
    metadata = metadata or {}
    sentences = _split_sentences(text)
    if not sentences:
        return []
    if len(sentences) == 1:
        return [Chunk(sentences[0], {**metadata, "strategy": "semantic", "chunk_index": 0})]
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
        embeddings = SentenceTransformer("all-MiniLM-L6-v2").encode(sentences, normalize_embeddings=True)
        similarities = [float(np.dot(embeddings[i - 1], embeddings[i])) for i in range(1, len(sentences))]
    except Exception:
        def lexical(a: str, b: str) -> float:
            left = set(re.findall(r"\w+", a.lower())); right = set(re.findall(r"\w+", b.lower()))
            return len(left & right) / max(1, len(left | right))
        similarities = [lexical(sentences[i - 1], sentences[i]) for i in range(1, len(sentences))]
    groups = [[sentences[0]]]
    for sentence, similarity in zip(sentences[1:], similarities, strict=True):
        if similarity < threshold:
            groups.append([sentence])
        else:
            groups[-1].append(sentence)
    return [Chunk(" ".join(group), {**metadata, "strategy": "semantic", "chunk_index": i}) for i, group in enumerate(groups)]


def chunk_hierarchical(
    text: str,
    parent_size: int = HIERARCHICAL_PARENT_SIZE,
    child_size: int = HIERARCHICAL_CHILD_SIZE,
    metadata: dict | None = None,
) -> tuple[list[Chunk], list[Chunk]]:
    metadata = metadata or {}
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    parent_texts = _pack(paragraphs or [text], parent_size)
    parents: list[Chunk] = []
    children: list[Chunk] = []
    for parent_index, parent_text in enumerate(parent_texts):
        parent_id = f"parent_{parent_index}"
        parents.append(Chunk(parent_text, {**metadata, "chunk_type": "parent", "parent_id": parent_id}, parent_id))
        child_texts = _pack(_split_sentences(parent_text) or [parent_text], child_size)
        for child_text in child_texts:
            children.append(
                Chunk(
                    child_text,
                    {**metadata, "chunk_type": "child", "child_index": len(children)},
                    parent_id,
                )
            )
    return parents, children


def chunk_structure_aware(text: str, metadata: dict | None = None) -> list[Chunk]:
    metadata = metadata or {}
    matches = list(re.finditer(r"^(#{1,3})\s+(.+?)\s*$", text, flags=re.MULTILINE))
    if not matches:
        return [Chunk(text.strip(), {**metadata, "strategy": "structure", "section": "document"})] if text.strip() else []
    output = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        output.append(Chunk(text[match.start():end].strip(), {**metadata, "strategy": "structure", "section": match.group(2).strip()}))
    return output
