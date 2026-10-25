import pytest

from app.knowledge.adapters.outbound.extraction.text_extractor import extract_text
from app.knowledge.application.ports import ExtractionFailed
from app.knowledge.domain.chunks import (
    MAX_CHUNK_CHARS,
    DocumentTooLarge,
    Segment,
    chunk_segments,
)
from knowledge_support import make_docx, make_pdf, make_pptx, make_xlsx

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


# chunking


def test_short_segments_become_one_chunk_each_with_their_location():
    chunks = chunk_segments([Segment("Travel policy.\n\nBook early.", "page 1"), Segment("Hotels.", "page 2")])

    assert [(c.position, c.content, c.location) for c in chunks] == [
        (0, "Travel policy.\n\nBook early.", "page 1"),
        (1, "Hotels.", "page 2"),
    ]


def test_long_text_is_split_within_the_limit_and_overlaps():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(20))

    chunks = chunk_segments([Segment(text)])

    assert len(chunks) > 1
    assert all(len(c.content) <= MAX_CHUNK_CHARS for c in chunks)
    # consecutive chunks share text, so a sentence at a boundary is not lost
    assert chunks[0].content[-40:].split()[-1] in chunks[1].content


def test_chunking_is_deterministic():
    segments = [Segment("alpha beta " * 400, "page 1")]

    assert chunk_segments(segments) == chunk_segments(segments)


def test_a_huge_unbroken_word_is_still_cut():
    chunks = chunk_segments([Segment("x" * 5000)])

    assert all(len(c.content) <= MAX_CHUNK_CHARS for c in chunks)


def test_documents_beyond_the_cost_limit_are_refused():
    with pytest.raises(DocumentTooLarge):
        chunk_segments([Segment("word " * 2000)], max_chunks=3)


def test_blank_text_gives_no_chunks():
    assert chunk_segments([Segment("  \n\n  ")]) == []


# extraction of every accepted format


def test_pdf_pages_are_extracted_with_page_numbers():
    segments = extract_text(make_pdf(["Travel budget is 5000", "Hotel limit 200"]), "application/pdf")

    assert [s.location for s in segments] == ["page 1", "page 2"]
    assert "Travel budget is 5000" in segments[0].text


def test_docx_keeps_headings_paragraphs_and_tables():
    segments = extract_text(make_docx("Leave policy", ["Twenty days per year."]), DOCX)

    assert segments[0].location == "Leave policy"
    assert "Twenty days per year." in segments[0].text
    assert any(s.location == "table 1" and "Region | North" in s.text for s in segments)


def test_xlsx_reads_values_per_sheet_without_evaluating_formulas():
    segments = extract_text(make_xlsx([["Item", "Cost"], ["Laptop", 1200], ["Total", "=SUM(B2:B2)"]]), XLSX)

    assert segments[0].location == "sheet Budget"
    assert "Laptop | 1200" in segments[0].text


def test_pptx_slides_are_extracted_in_order():
    segments = extract_text(make_pptx(["Q3 goals", "Hiring plan"]), PPTX)

    assert [(s.location, s.text) for s in segments] == [("slide 1", "Q3 goals"), ("slide 2", "Hiring plan")]


def test_txt_and_csv():
    assert extract_text("Plain notes".encode(), "text/plain")[0].text == "Plain notes"
    assert "Alice | Finance" in extract_text(b"name,dept\nAlice,Finance\n", "text/csv")[0].text


@pytest.mark.parametrize(
    ("content", "content_type"),
    [(b"%PDF-1.7 not really a pdf", "application/pdf"), (b"PK\x03\x04broken", DOCX),
     (b"\xff\xfe\x00bad", "text/plain"), (b"anything", "application/zip")],
)
def test_unreadable_files_raise_extraction_failed(content, content_type):
    with pytest.raises(ExtractionFailed):
        extract_text(content, content_type)
