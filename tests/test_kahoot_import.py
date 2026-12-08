"""Tests for the Kahoot! .xlsx importer. A minimal workbook is built in memory
with zipfile, so the tests exercise the real OOXML path with no dependency."""
import io
import zipfile

import pytest

from wapa.kahoot_import import ImportError_, parse_kahoot_xlsx


def _xlsx(sheets: dict[str, list[list[str]]]) -> bytes:
    """Build a tiny .xlsx (inline strings only) from {sheet name: rows}."""

    def esc(s: str) -> str:
        return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

    def col(i: int) -> str:
        out = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            out = chr(65 + r) + out
        return out

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        names = list(sheets)
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(names))) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{esc(n)}" sheetId="{i+1}" r:id="rId{i+1}"/>'
                             for i, n in enumerate(names)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                             f'Target="worksheets/sheet{i+1}.xml"/>' for i in range(len(names)))
                   + "</Relationships>")
        for i, name in enumerate(names):
            rows_xml = ""
            for ri, row in enumerate(sheets[name], start=1):
                cells = "".join(
                    f'<c r="{col(ci)}{ri}" t="inlineStr"><is><t>{esc(v)}</t></is></c>'
                    for ci, v in enumerate(row) if v != "")
                rows_xml += f'<row r="{ri}">{cells}</row>'
            z.writestr(f"xl/worksheets/sheet{i+1}.xml",
                       '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       f'<sheetData>{rows_xml}</sheetData></worksheet>')
    return buf.getvalue()


HEADER = ["Question - max 120 characters", "Answer 1 - max 75 characters",
          "Answer 2 - max 75 characters", "Answer 3 - max 75 characters",
          "Answer 4 - max 75 characters", "Time limit (sec)",
          "Correct answer(s) - choose at least one"]


def test_kahoot_template_classic():
    data = _xlsx({"Sheet1": [
        ["Kahoot! quiz spreadsheet"],
        HEADER,
        ["What is 2+2?", "3", "4", "5", "6", "20", "2"],
        ["Capital of France?", "Paris", "Rome", "Berlin", "Madrid", "30", "Paris"],
    ]})
    qs, skipped = parse_kahoot_xlsx(data)
    assert skipped == []
    assert [q["type"] for q in qs] == ["classic", "classic"]
    assert qs[0]["correct_index"] == 1 and qs[0]["timer"] == 20
    assert qs[1]["correct_index"] == 0 and qs[1]["timer"] == 30


def test_truefalse_detected():
    data = _xlsx({"Sheet1": [
        HEADER,
        ["The sky is green.", "True", "False", "", "", "10", "2"],
    ]})
    qs, _ = parse_kahoot_xlsx(data)
    assert qs[0]["type"] == "truefalse"
    assert qs[0]["correct_bool"] is False


def test_short_option_list_padded_to_four():
    data = _xlsx({"Sheet1": [
        HEADER,
        ["Pick one.", "Red", "Blue", "Green", "", "20", "3"],
    ]})
    qs, _ = parse_kahoot_xlsx(data)
    assert qs[0]["options"] == ["Red", "Blue", "Green", "—"]
    assert qs[0]["correct_index"] == 2


def test_rows_without_correct_answer_are_skipped():
    data = _xlsx({"Sheet1": [
        HEADER,
        ["Good one?", "A", "B", "C", "D", "20", "1"],
        ["No answer marked", "A", "B", "C", "D", "20", ""],
    ]})
    qs, skipped = parse_kahoot_xlsx(data)
    assert len(qs) == 1
    assert len(skipped) == 1 and "No answer marked" in skipped[0]


def test_raw_report_rows_grouped_by_question_number():
    data = _xlsx({"RawReportData Data": [
        ["Question Number", "Question", "Answer 1", "Answer 2",
         "Answer 3", "Answer 4", "Correct Answers",
         "Time Allotted to Answer (seconds)"],
        ["1", "What is 2+2?", "3", "4", "5", "6", "4", "20"],
        ["1", "What is 2+2?", "3", "4", "5", "6", "4", "20"],
        ["2", "Largest planet?", "Mars", "Jupiter", "Venus", "Earth", "Jupiter", "30"],
    ]})
    qs, _ = parse_kahoot_xlsx(data)
    assert len(qs) == 2
    assert qs[0]["correct_index"] == 1
    assert qs[1]["text"] == "Largest planet?"


def test_not_a_spreadsheet_raises():
    with pytest.raises(ImportError_):
        parse_kahoot_xlsx(b"%PDF-1.7 not a zip")


def test_workbook_with_no_questions_raises():
    with pytest.raises(ImportError_):
        parse_kahoot_xlsx(_xlsx({"Sheet1": [["just", "noise"]]}))


def test_csv_import():
    from wapa.kahoot_import import parse_quiz_csv
    csv_data = (
        "Question,Answer 1,Answer 2,Answer 3,Answer 4,Correct answer,Time limit (seconds)\n"
        "What is 2+2?,3,4,5,6,4,20\n"
        "The sky is blue.,True,False,,,True,10\n"
    ).encode("utf-8")
    qs, skipped = parse_quiz_csv(csv_data)
    assert len(qs) == 2 and not skipped
    assert qs[0]["type"] == "classic" and qs[0]["correct_index"] == 1
    assert qs[1]["type"] == "truefalse" and qs[1]["correct_bool"] is True


def test_csv_export_header_reimports():
    """The exact header the export route writes must be detected on import,
    so a Quizy export round-trips into Quizy."""
    from wapa.kahoot_import import parse_quiz_csv
    csv_data = (
        "Question,Answer 1,Answer 2,Answer 3,Answer 4,Correct answer,Time limit (seconds)\n"
        "Largest planet?,Mars,Jupiter,Venus,Earth,Jupiter,30\n"
    ).encode("utf-8-sig")
    qs, _ = parse_quiz_csv(csv_data)
    assert qs[0]["correct_index"] == 1 and qs[0]["timer"] == 30
