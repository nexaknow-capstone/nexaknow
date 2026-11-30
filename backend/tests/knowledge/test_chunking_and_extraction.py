import pytest

from app.knowledge.adapters.outbound.extraction.text_extractor import extract_text
from app.knowledge.application.ports import ExtractionFailed
from app.knowledge.domain.chunks import (
    MAX_CHUNK_CHARS,
    OVERLAP_CHARS,
    DocumentTooLarge,
    Segment,
    chunk_segments,
    is_heading,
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


# heading-aware chunking (docs/decisions/0032), on synthetic policy text

def body(label: str, words: int = 40) -> str:
    return f"{label} " + " ".join(f"{label.lower()}{i}" for i in range(words)) + "."


TABLE = (
    "| Condition | Second approver | | Request of 15 or more consecutive working days | Head of Department | "
    "| Request within a declared peak period | Site Operations Manager |"
)
POLICY = "\n\n".join([
    "SECTION 5 — APPROVAL WORKFLOW\n" + "=" * 40,
    "5.1 Response timescales", body("Timescales", 60),
    "5.2 Grounds for declining", body("Grounds", 70),
    "5.3 Secondary approval",
    "A second approval is required where any of the following applies:",
    TABLE,
    "5.4 Coverage minimums", body("Coverage", 50),
])


def last_unit(chunk) -> str:
    return chunk.content.split("\n\n")[-1]


@pytest.mark.parametrize("max_chars", [300, 450, 600, 1200])
def test_a_numbered_heading_stays_with_its_content(max_chars):
    chunks = chunk_segments([Segment(POLICY)], max_chars=max_chars, overlap=60)

    assert all(not is_heading(last_unit(c)) for c in chunks)
    [table] = [c for c in chunks if "Request of 15 or more consecutive" in c.content]
    # the heading, its lead-in and the table are together, in that order
    assert "5.3 Secondary approval\n\nA second approval is required where any of the following applies:\n\n| Condition" \
        in table.content
    # a chunk opening with a heading takes no text from the previous section
    assert all(not c.content.startswith(("grounds", "timescales", "coverage")) for c in chunks)
    assert all(len(c.content) <= max_chars for c in chunks)


def test_a_chunk_continuing_a_section_starts_with_its_heading():
    text = "\n\n".join(["3.1 Standard accrual rate"] + [body(f"Accrual{i}", 30) for i in range(12)])

    chunks = chunk_segments([Segment(text)], max_chars=400, overlap=60)

    assert len(chunks) > 3
    assert all(c.content.startswith("3.1 Standard accrual rate\n\n") for c in chunks)
    assert all(c.content.count("3.1 Standard accrual rate") == 1 for c in chunks)


def test_a_lead_in_line_stays_with_the_table_it_introduces():
    chunks = chunk_segments([Segment(POLICY)], max_chars=450, overlap=60)

    [table] = [c for c in chunks if "Request of 15 or more consecutive" in c.content]
    assert "A second approval is required where any of the following applies:" in table.content
    assert all(not last_unit(c).endswith(":") for c in chunks)


def test_txt_chunks_carry_their_section_as_location():
    chunks = chunk_segments([Segment("Introduction without a number.\n\n" + POLICY)], max_chars=450, overlap=60)

    assert chunks[0].location is None  # before any numbered heading
    [table] = [c for c in chunks if "Request of 15 or more consecutive" in c.content]
    assert table.location == "section 5.3"
    assert {c.location for c in chunks} >= {"section 5.1", "section 5.3", "section 5.4"}


def test_pdf_and_word_keep_their_own_locations():
    chunks = chunk_segments(
        [Segment(POLICY, "page 2"), Segment("Approvals\n\n" + body("Word", 20), "Approvals")],
        max_chars=450, overlap=60,
    )

    assert {c.location for c in chunks} == {"page 2", "Approvals"}


@pytest.mark.parametrize(
    "text",
    [
        "2.0 days per month",
        "1 September 2026",
        "1. employee submits the request",
        "5.3 Secondary approval ........ 12",
        "4.1 The request is approved by the line manager.",
        "5.3 " + "Long heading " * 12,
        "Secondary approval",
        "",
    ],
)
def test_numbers_dates_list_items_sentences_and_contents_lines_are_not_headings(text):
    assert not is_heading(text)


@pytest.mark.parametrize(
    "text",
    ["5.3 Secondary approval", "5.3. Secondary approval", "2. Scope", "SECTION 5 — APPROVAL WORKFLOW",
     "6.1\tThe\tcycle-count\tprogramme", "10.2 Authorisation thresholds", "7.1 Escalation code STOCK-DELTA-6419"],
)
def test_numbered_headings_are_recognised(text):
    assert is_heading(text)


def test_a_heading_carries_across_pages_and_never_ends_a_page_chunk():
    pages = [
        Segment(body("Counting", 40) + "\n\n7.1 Escalation code", "page 4"),
        Segment(body("Escalation", 120), "page 5", continues=True),
    ]

    chunks = chunk_segments(pages, max_chars=400, overlap=60)

    page4 = [c for c in chunks if c.location == "page 4"]
    page5 = [c for c in chunks if c.location == "page 5"]
    assert all(not is_heading(last_unit(c)) for c in page4)
    assert page5[0].content.startswith("7.1 Escalation code\n\nEscalation ")
    assert all(c.content.startswith("7.1 Escalation code") for c in page5)


def test_a_section_continuing_on_the_next_page_keeps_its_heading():
    pages = [
        Segment("7.1 Escalation code\n\n" + body("Escalation", 30), "page 4"),
        Segment(body("Continued", 120), "page 5", continues=True),
    ]

    chunks = chunk_segments(pages, max_chars=400, overlap=60)

    page5 = [c for c in chunks if c.location == "page 5"]
    assert len(page5) > 1
    assert all(c.content.startswith("7.1 Escalation code\n\n") for c in page5)


def test_a_new_word_section_does_not_inherit_the_previous_heading():
    chunks = chunk_segments(
        [Segment(POLICY, "Approvals"), Segment(body("Leave", 120), "Unpaid leave")],
        max_chars=400, overlap=60,
    )

    assert all(not c.content.startswith("5.4 Coverage minimums") for c in chunks if c.location == "Unpaid leave")


# the chunking before 0032, kept as a reference: text without headings or
# lead-in lines must still be cut exactly as it was
def previous_chunking(segments, max_chars=MAX_CHUNK_CHARS, overlap=OVERLAP_CHARS):
    from app.knowledge.domain.chunks import Chunk, _split_long

    chunks = []
    for segment in segments:
        units = []
        for paragraph in segment.text.replace("\r\n", "\n").split("\n\n"):
            normalized = " ".join(paragraph.split())
            if normalized:
                units.extend(_split_long(normalized, max_chars - overlap - 1))
        current, previous_tail = "", ""
        for unit in units:
            candidate = f"{current}\n\n{unit}" if current else unit
            if len(candidate) <= max_chars:
                current = candidate
                continue
            chunks.append(Chunk(len(chunks), current, segment.location))
            previous_tail = current[-overlap:].split(" ", 1)[-1] if overlap else ""
            current = f"{previous_tail} {unit}".strip() if previous_tail else unit
        if current:
            chunks.append(Chunk(len(chunks), current, segment.location))
    return chunks


@pytest.mark.parametrize(
    "segments",
    [
        [Segment("\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(20)))],
        [Segment("alpha beta " * 400, "page 1"), Segment("gamma " * 300, "page 2", continues=True)],
        [Segment("x" * 5000)],
        [Segment("Travel policy.\n\nBook early.", "page 1"), Segment("Hotels.", "page 2")],
    ],
)
def test_text_without_headings_or_lead_ins_is_chunked_exactly_as_before(segments):
    assert chunk_segments(segments) == previous_chunking(segments)


def test_pdf_heading_lines_become_their_own_paragraphs_and_other_lines_are_left_as_they_are():
    pdf = make_pdf([
        "Inventory manual\nCounts happen weekly\nat every site",
        "7.1 Escalation code STOCK-DELTA-6419\nA confirmed variance\nis escalated the same day",
    ])

    first, second = extract_text(pdf, "application/pdf")

    assert (first.location, first.continues, second.location, second.continues) == ("page 1", False, "page 2", True)
    assert "\n\n" not in first.text
    assert [line for line in first.text.split("\n") if line] == ["Inventory manual", "Counts happen weekly", "at every site"]
    assert "\n\n7.1 Escalation code STOCK-DELTA-6419\n\n" in second.text
    assert "A confirmed variance\nis escalated the same day" in second.text
