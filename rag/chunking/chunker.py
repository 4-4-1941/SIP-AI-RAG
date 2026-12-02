from __future__ import annotations

import re
from dataclasses import dataclass

from rag.ingestion.loader import Document

PAGE_MARKER = re.compile(r"\[\[PAGINA\s+(\d+)\]\]", re.IGNORECASE)
HORIZONTAL_SPACES = re.compile(r"[ \t]+")
EXCESS_NEWLINES = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    source_path: str
    title: str
    chunk_index: int
    text: str
    metadata: dict | None = None


def _clean_text(text: str) -> str:
    """Normaliza espacios horizontales sin destruir saltos de línea ni viñetas."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = HORIZONTAL_SPACES.sub(" ", text)
    text = EXCESS_NEWLINES.sub("\n\n", text)
    return text.strip()


def _segments(document: Document) -> list[tuple[str, dict | None]]:
    """Divide PDF/texto marcado por página sin perder trazabilidad."""
    matches = list(PAGE_MARKER.finditer(document.text))
    if not matches:
        return [(document.text, document.metadata)]

    segments: list[tuple[str, dict | None]] = []
    for pos, match in enumerate(matches):
        start = match.end()
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(document.text)
        text = document.text[start:end].strip()
        if not text:
            continue
        metadata = dict(document.metadata or {})
        metadata["pagina"] = int(match.group(1))
        segments.append((text, metadata))
    return segments


def _find_split_point(text: str, start: int, max_end: int) -> int:
    """Busca un límite natural (párrafo, línea u oración) antes de max_end."""
    if max_end >= len(text):
        return len(text)

    window = text[start:max_end]
    min_acceptable = int(len(window) * 0.5)

    for sep in ("\n\n", "\n", ". ", "; ", ", "):
        idx = window.rfind(sep)
        if idx >= min_acceptable:
            return start + idx + len(sep)

    space_idx = window.rfind(" ")
    if space_idx > 0:
        return start + space_idx

    return max_end


def _find_overlap_start(text: str, end: int, overlap: int) -> int:
    """Retrocede desde end buscando inicio de línea u oración para el overlap."""
    if overlap <= 0:
        return end

    target = max(0, end - overlap)
    window = text[target:end]

    for sep in ("\n", ". "):
        idx = window.find(sep)
        if idx != -1 and (target + idx + len(sep)) < end:
            return target + idx + len(sep)

    space_idx = window.find(" ")
    if space_idx != -1 and (target + space_idx + 1) < end:
        return target + space_idx + 1

    return target


def chunk_document(document: Document, chunk_size: int = 1500, overlap: int = 250) -> list[Chunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size debe ser mayor que 0.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap debe ser >= 0 y menor que chunk_size.")

    chunks: list[Chunk] = []
    index = 0
    tail_carryover = ""

    for source_text, metadata in _segments(document):
        cleaned = _clean_text(source_text)
        if not cleaned:
            continue

        text = f"{tail_carryover}\n{cleaned}".strip() if tail_carryover else cleaned
        start = 0

        while start < len(text):
            max_end = min(start + chunk_size, len(text))
            end = _find_split_point(text, start, max_end)

            segment = text[start:end].strip()
            if segment:
                page = (metadata or {}).get("pagina")
                suffix = f":p{page}" if page is not None else ""
                chunks.append(
                    Chunk(
                        chunk_id=f"{document.document_id}{suffix}:{index}",
                        document_id=document.document_id,
                        source_path=document.source_path,
                        title=document.title,
                        chunk_index=index,
                        text=segment,
                        metadata=metadata,
                    )
                )
                index += 1

            if end >= len(text):
                break

            next_start = _find_overlap_start(text, end, overlap)
            start = next_start if next_start > start else end

        if overlap > 0 and len(cleaned) > overlap:
            carry_start = _find_overlap_start(cleaned, len(cleaned), overlap)
            tail_carryover = cleaned[carry_start:].strip()
        else:
            tail_carryover = cleaned

    return chunks
