import csv
import io

from app.knowledge.application.ports import ExtractionFailed
from app.knowledge.domain.chunks import Segment, is_heading

# text extraction for the formats uploads accept (docs/decisions/0011,
# 0022). Structure is kept where the format has it: one segment per PDF page,
# Word section (by heading), Excel sheet and PowerPoint slide, so citations
# can say where an answer came from. Content is data only: nothing here
# runs macros, formulas, links or embedded objects

# bounds the work for one document (specification §18)
MAX_EXTRACTED_CHARS = 600_000


def extract_text(content: bytes, content_type: str) -> list[Segment]:
    try:
        segments = _EXTRACTORS[content_type](content)
    except KeyError:
        raise ExtractionFailed("unsupported content type") from None
    except ExtractionFailed:
        raise
    except Exception as error:  # noqa: BLE001 - any parser error means "unreadable"
        raise ExtractionFailed(type(error).__name__) from None
    total, kept = 0, []
    for segment in segments:
        if not segment.text.strip():
            continue
        total += len(segment.text)
        if total > MAX_EXTRACTED_CHARS:
            break
        kept.append(segment)
    return kept


def _pdf(content: bytes) -> list[Segment]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    return [
        Segment(_heading_paragraphs(page.extract_text() or ""), f"page {number}", continues=number > 1)
        for number, page in enumerate(reader.pages, start=1)
    ]


# pypdf separates a page's lines with single line breaks, so a page reads as
# one paragraph and its headings cannot be told apart (docs/decisions/0032).
# Each line that is a numbered heading gets a paragraph of its own; every
# other line is left exactly as it is
def _heading_paragraphs(text: str) -> str:
    return "\n".join(f"\n\n{line}\n\n" if is_heading(line) else line for line in text.split("\n"))


def _docx(content: bytes) -> list[Segment]:
    from docx import Document

    document = Document(io.BytesIO(content))
    segments, heading, lines = [], None, []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        if paragraph.style is not None and paragraph.style.name.lower().startswith("heading"):
            if lines:
                segments.append(Segment("\n\n".join(lines), heading))
            heading, lines = text, [text]
        else:
            lines.append(text)
    if lines:
        segments.append(Segment("\n\n".join(lines), heading))
    for number, table in enumerate(document.tables, start=1):
        rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
        segments.append(Segment("\n".join(rows), f"table {number}"))
    return segments


def _xlsx(content: bytes) -> list[Segment]:
    from openpyxl import load_workbook

    # read_only and data_only: cached values only, formulas are never evaluated
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    segments = []
    for sheet in workbook.worksheets:
        rows = []
        for row in sheet.iter_rows(values_only=True):
            values = [str(v) for v in row if v is not None and str(v).strip()]
            if values:
                rows.append(" | ".join(values))
        segments.append(Segment("\n".join(rows), f"sheet {sheet.title}"))
    workbook.close()
    return segments


def _pptx(content: bytes) -> list[Segment]:
    from pptx import Presentation

    presentation = Presentation(io.BytesIO(content))
    segments = []
    for number, slide in enumerate(presentation.slides, start=1):
        texts = [
            shape.text_frame.text.strip()
            for shape in slide.shapes
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip()
        ]
        segments.append(Segment("\n\n".join(texts), f"slide {number}"))
    return segments


def _txt(content: bytes) -> list[Segment]:
    return [Segment(content.decode("utf-8"), None)]


def _csv(content: bytes) -> list[Segment]:
    reader = csv.reader(io.StringIO(content.decode("utf-8")))
    rows = [" | ".join(cell.strip() for cell in row if cell.strip()) for row in reader]
    return [Segment("\n".join(r for r in rows if r), None)]


_EXTRACTORS = {
    "application/pdf": _pdf,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _docx,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": _xlsx,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": _pptx,
    "text/plain": _txt,
    "text/csv": _csv,
}
