"""Runs real camelot over a small PDF laid out like FSANZ's.

The other parsing tests use canned cells, so they can't notice a camelot
release that changes how it marks superscripts (``flag_size``).
"""

import pytest

from dataview import nfr

BODY, SMALL = 10, 6.5
COLUMNS = (50, 200, 330, 560)


def words(*parts):
    """A line of text; ``^x`` is a raised small mark, ``~x`` one that isn't shown (Word's anchors)."""
    ops, small = [f"/F1 {BODY} Tf 0 Ts 0 Tr"], False
    for part in parts:
        mark = part[:1] in "^~"
        if mark or small:
            ops.append(f"/F1 {SMALL} Tf 3.5 Ts" if mark else f"/F1 {BODY} Tf 0 Ts")
        ops.append(f"{3 if part[:1] == '~' else 0} Tr ({part[1:] if mark else part}) Tj")
        small = mark
    return " ".join(ops)


def make_pdf(rows, footnotes):
    content, y, edges = [], 780, [780]
    for row in rows:
        for x, line in zip(COLUMNS, row, strict=False):
            content.append(f"BT 1 0 0 1 {x + 5} {y - 14} Tm {line} ET")
        y -= 24
        edges.append(y)
    for edge in edges:
        content.append(f"{COLUMNS[0]} {edge} m {COLUMNS[-1]} {edge} l S")
    for x in COLUMNS:
        content.append(f"{x} {edges[0]} m {x} {edges[-1]} l S")
    for i, note in enumerate(footnotes):
        content.append(f"BT 1 0 0 1 50 {120 - 14 * i} Tm {words(note)} ET")
    stream = "\n".join(content).encode("cp1252")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 5 0 R"
        b" /Resources << /Font << /F1 4 0 R >> >> >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    ]
    pdf, offsets = b"%PDF-1.7\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return pdf + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)


HEADER = [words("Food or food ingredient"), words("Outcome View"), words("Justification/Comment")]
VIEW = words("• Not novel food")


@pytest.fixture(scope="module")
def rows():
    return nfr.extract_rows(
        make_pdf(
            [
                HEADER,
                [words("Bacillus"), VIEW, words("Up to 1 x 10", "^9", " CFU per serve")],
                [words("Lactobacillus"), VIEW, words("From 10", "^8", " to 10", "^10", " CFU")],
                [words("ClearTaste", "^TM", " 2016"), VIEW, words("Fine.")],
                [words("Abalone"), VIEW, words("Meets Standard", "^1", "~0F", " 1.2.3 now.")],
                [words("Chia oil", "^2", "~1F"), VIEW, words("Safe at 10", "^9", " CFU", "^3", "~2F")],
            ],
            ["1 First note.", "2 Second note.", "3 Third note."],
        )
    )


def marked(segments):
    return "".join({"text": "{}", "sup": "^{}", "fn": "[{}]"}[kind].format(value) for kind, value in segments)


def test_exponents_and_symbols_stay_where_they_were_written(rows):
    assert marked(rows[0]["justification"]) == "Up to 1 x 10^9 CFU per serve"
    assert marked(rows[1]["justification"]) == "From 10^8 to 10^10 CFU"
    assert marked(rows[2]["food"]) == "ClearTaste™ 2016"


def test_footnotes_are_found_and_explained(rows):
    assert marked(rows[3]["justification"]) == "Meets Standard[1] 1.2.3 now."
    assert marked(rows[4]["food"]) == "Chia oil[2]"
    assert marked(rows[4]["justification"]) == "Safe at 10^9 CFU[3]"
    assert [[(n["n"], n["text"]) for n in row["notes"]] for row in rows[3:]] == [
        [("1", "First note.")],
        [("2", "Second note."), ("3", "Third note.")],
    ]


def test_footnotes_are_found_without_words_anchors():
    """FSANZ's December 2026 PDF has no hidden anchors."""
    rows = nfr.extract_rows(
        make_pdf(
            [
                HEADER,
                [words("Cordyceps", "^3"), VIEW, words("Up to 1 x 10", "^9", " CFU")],
                [words("Mate 2021", "^10"), VIEW, words("From 10", "^8", " to 10", "^10", " CFU")],
                [words("Hovenia 2021", "^9"), VIEW, words("In the Code.", "^11")],
            ],
            ["3 Third note.", "9 Ninth note.", "10 Tenth note.", "11 Eleventh note."],
        )
    )
    assert [marked(row["food"]) for row in rows] == ["Cordyceps[3]", "Mate 2021[10]", "Hovenia 2021[9]"]
    assert [marked(row["justification"]) for row in rows] == [
        "Up to 1 x 10^9 CFU",
        "From 10^8 to 10^10 CFU",
        "In the Code.[11]",
    ]
    assert [[(n["n"], n["text"]) for n in row["notes"]] for row in rows] == [
        [("3", "Third note.")],
        [("10", "Tenth note.")],
        [("9", "Ninth note."), ("11", "Eleventh note.")],
    ]
