"""BlockBuilder: two-phase markdown → Notion blocks conversion.

Phase 1 (sanitize): Normalize OCR markdown
Phase 2 (convert): Clean markdown → Notion block objects
"""

from __future__ import annotations

import re
import unicodedata

# --- Phase 1: Sanitize ---

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r" {2,}")
_BROKEN_HEADING_RE = re.compile(r"^(#{1,6})([^\s#])", re.MULTILINE)


def sanitize(markdown: str) -> str:
    """Normalize OCR markdown for conversion."""
    text = unicodedata.normalize("NFC", markdown)
    text = _CONTROL_RE.sub("", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _BROKEN_HEADING_RE.sub(r"\1 \2", text)
    return text


# --- Phase 2: Convert ---

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
_BULLET_RE = re.compile(r"^[-*+]\s+(.+)$")
_NUMBERED_RE = re.compile(r"^\d+\.\s+(.+)$")
_QUOTE_RE = re.compile(r"^>\s*(.+)$")
_IMAGE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")
_DIVIDER_RE = re.compile(r"^---+$")
_EQUATION_BLOCK_RE = re.compile(r"^\$\$(.+)\$\$$")
_TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")

MAX_TEXT_LENGTH = 2000


def convert(markdown: str) -> list[dict]:
    """Convert sanitized markdown to Notion block objects."""
    lines = markdown.split("\n")
    blocks: list[dict] = []
    i = 0

    while i < len(lines):
        line = lines[i]

        # Code block
        if line.strip().startswith("```"):
            lang = line.strip().removeprefix("```").strip()
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            blocks.append(_code_block("\n".join(code_lines), lang or "plain text"))
            continue

        # Block equation (multi-line $$...$$)
        if line.strip() == "$$":
            eq_lines: list[str] = []
            i += 1
            while i < len(lines) and lines[i].strip() != "$$":
                eq_lines.append(lines[i])
                i += 1
            i += 1
            blocks.append(_equation_block("\n".join(eq_lines)))
            continue

        # Table
        stripped = line.strip()
        if (
            stripped.startswith("|")
            and stripped.endswith("|")
            and i + 1 < len(lines)
            and _TABLE_SEP_RE.match(lines[i + 1].strip())
        ):
            blocks.append(_parse_table(lines, i))
            # Skip past table
            i += 2  # header + separator
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                i += 1
            continue

        # Single-line patterns
        m = _HEADING_RE.match(stripped)
        if m:
            level = min(len(m.group(1)), 3)
            blocks.append(_heading_block(m.group(2), level))
            i += 1
            continue

        if _DIVIDER_RE.match(stripped):
            blocks.append({"type": "divider", "divider": {}})
            i += 1
            continue

        m = _IMAGE_RE.match(stripped)
        if m:
            blocks.append(_image_block(m.group(2), m.group(1)))
            i += 1
            continue

        m = _EQUATION_BLOCK_RE.match(stripped)
        if m:
            blocks.append(_equation_block(m.group(1)))
            i += 1
            continue

        m = _BULLET_RE.match(stripped)
        if m:
            blocks.append(_list_item_block(m.group(1), "bulleted_list_item"))
            i += 1
            continue

        m = _NUMBERED_RE.match(stripped)
        if m:
            blocks.append(_list_item_block(m.group(1), "numbered_list_item"))
            i += 1
            continue

        m = _QUOTE_RE.match(stripped)
        if m:
            blocks.append(_quote_block(m.group(1)))
            i += 1
            continue

        # Empty line
        if not stripped:
            i += 1
            continue

        # Paragraph (default fallback)
        blocks.extend(_paragraph_blocks(stripped))
        i += 1

    return blocks if blocks else [_paragraph_block("")]


# --- Phase 3: Chunk ---


def chunk_blocks(blocks: list[dict], max_size: int = 100) -> list[list[dict]]:
    """Split blocks into groups of at most max_size, preserving order."""
    if not blocks:
        return [[]]
    return [blocks[i : i + max_size] for i in range(0, len(blocks), max_size)]


# --- Block constructors ---


def _rich_text(text: str) -> list[dict]:
    return [{"type": "text", "text": {"content": text}}]


def _split_text(text: str) -> list[str]:
    """Split text into chunks of at most MAX_TEXT_LENGTH chars."""
    if len(text) <= MAX_TEXT_LENGTH:
        return [text]
    chunks: list[str] = []
    while text:
        if len(text) <= MAX_TEXT_LENGTH:
            chunks.append(text)
            break
        # Try to split at sentence boundary
        cut = text.rfind(". ", 0, MAX_TEXT_LENGTH)
        if cut == -1 or cut < MAX_TEXT_LENGTH // 2:
            # Try word boundary
            cut = text.rfind(" ", 0, MAX_TEXT_LENGTH)
        if cut == -1 or cut < MAX_TEXT_LENGTH // 4:
            cut = MAX_TEXT_LENGTH
        else:
            cut += 1  # include the space/period
        chunks.append(text[:cut])
        text = text[cut:]
    return chunks


def _paragraph_block(text: str) -> dict:
    return {
        "type": "paragraph",
        "paragraph": {"rich_text": _rich_text(text[:MAX_TEXT_LENGTH])},
    }


def _paragraph_blocks(text: str) -> list[dict]:
    return [_paragraph_block(chunk) for chunk in _split_text(text)]


def _heading_block(text: str, level: int) -> dict:
    key = f"heading_{level}"
    return {
        "type": key,
        key: {"rich_text": _rich_text(text[:MAX_TEXT_LENGTH])},
    }


def _list_item_block(text: str, block_type: str) -> dict:
    return {
        "type": block_type,
        block_type: {"rich_text": _rich_text(text[:MAX_TEXT_LENGTH])},
    }


def _quote_block(text: str) -> dict:
    return {
        "type": "quote",
        "quote": {"rich_text": _rich_text(text[:MAX_TEXT_LENGTH])},
    }


def _code_block(code: str, language: str) -> dict:
    return {
        "type": "code",
        "code": {
            "rich_text": _rich_text(code[:MAX_TEXT_LENGTH]),
            "language": language,
        },
    }


def _image_block(url: str, caption: str = "") -> dict:
    block: dict = {
        "type": "image",
        "image": {
            "type": "external",
            "external": {"url": url},
        },
    }
    if caption:
        block["image"]["caption"] = _rich_text(caption[:MAX_TEXT_LENGTH])
    return block


def _equation_block(expression: str) -> dict:
    return {
        "type": "equation",
        "equation": {"expression": expression[:MAX_TEXT_LENGTH]},
    }


def _parse_table(lines: list[str], start: int) -> dict:
    """Parse a markdown table starting at `start` into a Notion table block."""
    header_line = lines[start].strip()
    headers = [c.strip() for c in header_line.strip("|").split("|")]
    width = len(headers)

    rows: list[list[str]] = []
    j = start + 2  # skip header + separator
    while j < len(lines):
        row_line = lines[j].strip()
        if not (row_line.startswith("|") and row_line.endswith("|")):
            break
        cells = [c.strip() for c in row_line.strip("|").split("|")]
        # Pad or trim to match header width
        cells = (cells + [""] * width)[:width]
        rows.append(cells)
        j += 1

    table_rows = []
    # Header row
    table_rows.append({
        "type": "table_row",
        "table_row": {"cells": [[{"type": "text", "text": {"content": h}}] for h in headers]},
    })
    # Data rows
    for row in rows:
        table_rows.append({
            "type": "table_row",
            "table_row": {"cells": [[{"type": "text", "text": {"content": c}}] for c in row]},
        })

    return {
        "type": "table",
        "table": {
            "table_width": width,
            "has_column_header": True,
            "has_row_header": False,
            "children": table_rows,
        },
    }
