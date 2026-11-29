import hashlib
import io
import math
import re

from app.knowledge.adapters.outbound.embeddings.openai_embeddings import EMBEDDING_DIMENSIONS
from app.knowledge.application.ports import EmbeddingsUnavailable

# shared by the knowledge tests: deterministic stand-ins, no network


# bag of words hashed into the real vector size and normalized, so texts
# sharing words are similar and unrelated texts are not
class FakeEmbeddings:
    dimensions = EMBEDDING_DIMENSIONS
    # bag-of-words similarities are low: the original threshold suits them
    min_similarity = 0.30

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0
        # the texts embedded as search questions, kept apart from documents
        self.queries: list[str] = []

    def embed(self, texts):
        self.calls += 1
        if self.fail:
            raise EmbeddingsUnavailable("provider down")
        return [embed_text(t) for t in texts]

    def embed_query(self, text):
        self.calls += 1
        if self.fail:
            raise EmbeddingsUnavailable("provider down")
        self.queries.append(text)
        return embed_text(text)


def embed_text(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in re.findall(r"\w+", text.lower()):
        index = int(hashlib.sha256(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS
        vector[index] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


# a minimal, valid one-page-per-text PDF with real text objects
def make_pdf(pages: list[str]) -> bytes:
    objects = ["<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(len(pages)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>")
    font_number = 3 + len(pages) * 2
    for i, text in enumerate(pages):
        content_number = 4 + i * 2
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_number} 0 R >> >> /Contents {content_number} 0 R >>"
        )
        def safe(line: str) -> str:
            return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

        if "\n" in text:
            # one text line per line, each 14 points below the previous one
            lines = " ".join(f"({safe(line)}) Tj 0 -14 Td" for line in text.split("\n"))
            stream = f"BT /F1 12 Tf 72 720 Td {lines} ET"
        else:
            stream = f"BT /F1 12 Tf 72 720 Td ({safe(text)}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def make_docx(heading: str, paragraphs: list[str]) -> bytes:
    from docx import Document

    document = Document()
    document.add_heading(heading, level=1)
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Region"
    table.rows[0].cells[1].text = "North"
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def make_xlsx(rows: list[list]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Budget"
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def make_pptx(slides: list[str]) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches

    presentation = Presentation()
    for text in slides:
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
        box.text_frame.text = text
    out = io.BytesIO()
    presentation.save(out)
    return out.getvalue()
