"""Import questions from a Kahoot! spreadsheet (.xlsx) — standard library only.

Kahoot! lets a paying teacher download a post-game report. The report's Excel
export (or a PDF report run through a pdf-to-xlsx converter, which keeps the
full Q&A list) contains the questions, the answer options and the correct
answer(s). This module parses such a workbook and returns question dicts in
the exact shape ``store.validate_question`` accepts, so one upload becomes a
ready-to-play quiz.

An .xlsx file is a ZIP of XML parts, so ``zipfile`` + ``xml.etree`` read it
without adding any dependency (spec §2: the stack list is closed).

Supported layouts, detected per sheet:

* Kahoot!'s own quiz spreadsheet template and most report exports/conversions:
  a header row containing "Question", "Answer 1".."Answer N", optionally
  "Time limit" and "Correct answer(s)"; one question per row.
* Report raw-data sheets ("Question Number" + "Question" headers): rows are
  per-player, so rows are grouped by question number and the first row of each
  group supplies the question, options and correct answer.

Only the uploaded bytes are read; nothing is written to disk.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"

MAX_CELLS = 200_000          # safety cap for a hostile or absurd workbook
CHECK_MARKS = {"✓", "✔", "x", "yes", "correct", "true"}


class ImportError_(ValueError):
    """Safe-to-display message for the admin UI."""


# -- low-level xlsx reading ---------------------------------------------------
def _col_index(ref: str) -> int:
    """Convert a cell reference like 'B7' to a zero-based column index."""
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return n - 1


def _shared_strings(z: zipfile.ZipFile) -> list[str]:
    try:
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    out = []
    for si in root.iter(f"{NS}si"):
        # A shared string is either one <t> or several rich-text runs.
        out.append("".join(t.text or "" for t in si.iter(f"{NS}t")))
    return out


def _sheets(z: zipfile.ZipFile) -> list[tuple[str, str]]:
    """Return (sheet name, zip path) pairs in workbook order."""
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target_by_rid = {}
    for rel in rels.iter(f"{NS_PKG}Relationship"):
        tgt = rel.get("Target", "")
        if tgt.startswith("/"):
            tgt = tgt.lstrip("/")
        else:
            tgt = "xl/" + tgt
        target_by_rid[rel.get("Id")] = tgt
    out = []
    for sh in wb.iter(f"{NS}sheet"):
        path = target_by_rid.get(sh.get(f"{NS_REL}id"))
        if path:
            out.append((sh.get("name", ""), path))
    return out


def _grid(z: zipfile.ZipFile, path: str, strings: list[str]) -> list[list[str]]:
    """One worksheet as a list of rows of trimmed cell strings."""
    root = ET.fromstring(z.read(path))
    rows: list[list[str]] = []
    cells = 0
    for row in root.iter(f"{NS}row"):
        out_row: list[str] = []
        for c in row.iter(f"{NS}c"):
            cells += 1
            if cells > MAX_CELLS:
                raise ImportError_("That spreadsheet is too large to import.")
            idx = _col_index(c.get("r", "A1"))
            t = c.get("t", "")
            val = ""
            if t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{NS}t"))
            else:
                v = c.find(f"{NS}v")
                if v is not None and v.text is not None:
                    if t == "s":
                        i = int(v.text)
                        val = strings[i] if 0 <= i < len(strings) else ""
                    elif t == "b":
                        val = "True" if v.text == "1" else "False"
                    else:
                        val = v.text
            while len(out_row) <= idx:
                out_row.append("")
            out_row[idx] = val.strip()
        rows.append(out_row)
    return rows


def read_workbook(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """Every sheet of the workbook as (name, grid). Raises ImportError_ on a
    file that is not a readable .xlsx."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        strings = _shared_strings(z)
        return [(name, _grid(z, path, strings)) for name, path in _sheets(z)]
    except ImportError_:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError) as e:
        raise ImportError_("That file does not look like an .xlsx spreadsheet. "
                           "If you have the PDF report, convert it to .xlsx first.") from e


# -- header detection ---------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", s.lower()).strip()


def _find_header(grid: list[list[str]]) -> tuple[int, dict] | None:
    """Find the header row and map the columns we understand.

    Returns (row index, cols) where cols has: question, answers (list of column
    indexes in answer order), correct, time, qnum — missing ones are None/[].
    """
    for ri, row in enumerate(grid[:40]):
        cols = {"question": None, "answers": [], "correct": None,
                "time": None, "qnum": None}
        answers: list[tuple[int, int]] = []
        for ci, cell in enumerate(row):
            h = _norm(cell)
            if not h:
                continue
            if h.startswith("question number"):
                cols["qnum"] = ci
            elif h.startswith("question"):
                # Prefer the first plain "question" column for the text.
                if cols["question"] is None:
                    cols["question"] = ci
            m = re.match(r"(?:answer|option|answer option)\s*(\d+)", h)
            if m:
                answers.append((int(m.group(1)), ci))
            if h.startswith("correct"):
                cols["correct"] = ci
            if h.startswith(("time limit", "time allotted", "timer")):
                cols["time"] = ci
        if cols["question"] is not None and len(answers) >= 2:
            cols["answers"] = [ci for _, ci in sorted(answers)]
            return ri, cols
    return None


# -- question building --------------------------------------------------------
def _cell(row: list[str], ci) -> str:
    if ci is None or ci >= len(row):
        return ""
    return row[ci]


def _correct_index(raw: str, options: list[str]) -> int | None:
    """Resolve a 'Correct answer(s)' cell to a zero-based option index. The
    cell may hold '2', '1,3' (first one wins), 'Answer 2', or the option text."""
    raw = raw.strip()
    if not raw:
        return None
    # A report's cell holds the correct option's text, so an exact text match
    # wins — otherwise a numeric option like "4" would be misread as position 4.
    low = raw.lower()
    for i, opt in enumerate(options):
        if opt.lower() == low:
            return i
    m = re.match(r"(?:answer\s*)?(\d+)$", raw, re.I)
    if m:
        i = int(m.group(1)) - 1
        if 0 <= i < len(options):
            return i
    # "1,3" — several correct answers; the first one becomes the game's answer.
    m = re.match(r"(\d+)\s*[,;]", raw)
    if m:
        i = int(m.group(1)) - 1
        if 0 <= i < len(options):
            return i
    return None


def _build_question(text: str, options: list[str], correct_raw: str,
                    time_raw: str) -> dict:
    """One row's cells to a validate_question-ready dict. Raises ImportError_
    when the row cannot become a playable question."""
    options = [o for o in options if o]
    if not text:
        raise ImportError_("missing question text")
    if len(options) < 2:
        raise ImportError_("fewer than 2 answer options")

    timer = 20
    m = re.search(r"\d+", time_raw or "")
    if m:
        timer = max(5, min(240, int(m.group())))

    ci = _correct_index(correct_raw, options)

    # Two True/False options become a true/false question.
    low = [o.lower() for o in options]
    if len(options) == 2 and set(low) == {"true", "false"}:
        if ci is None:
            cr = (correct_raw or "").strip().lower()
            ci = low.index(cr) if cr in low else None
        if ci is None:
            raise ImportError_("no correct answer marked")
        return {"type": "truefalse", "text": text, "timer": timer,
                "max_points": 1000, "correct_bool": low[ci] == "true"}

    if ci is None:
        raise ImportError_("no correct answer marked")
    # The game plays classic questions with exactly 4 options; Kahoot! allows
    # 2-4, so short rows are padded with a visible dash placeholder.
    options = (options + ["—"] * 4)[:4]
    return {"type": "classic", "text": text, "timer": timer,
            "max_points": 1000, "options": options, "correct_index": ci}


def _questions_from_grid(grid: list[list[str]]) -> tuple[list[dict], list[str]]:
    found = _find_header(grid)
    if not found:
        return [], []
    hi, cols = found
    questions: list[dict] = []
    skipped: list[str] = []
    seen_qnums: set[str] = set()
    for row in grid[hi + 1:]:
        text = _cell(row, cols["question"])
        opts = [_cell(row, ci) for ci in cols["answers"]]
        if not text and not any(opts):
            continue
        if cols["qnum"] is not None:
            # Raw report sheets repeat the question once per player: keep the
            # first row of each question number only.
            qn = _cell(row, cols["qnum"])
            if qn in seen_qnums:
                continue
            seen_qnums.add(qn)
        try:
            questions.append(_build_question(
                text, opts, _cell(row, cols["correct"]), _cell(row, cols["time"])))
        except ImportError_ as e:
            skipped.append(f"“{(text or '(no text)')[:60]}” — {e}")
    return questions, skipped


def parse_kahoot_xlsx(data: bytes) -> tuple[list[dict], list[str]]:
    """All importable questions in the workbook, plus human-readable notes for
    the rows that were skipped. Raises ImportError_ when nothing at all can be
    imported."""
    questions: list[dict] = []
    skipped: list[str] = []
    for _name, grid in read_workbook(data):
        qs, sk = _questions_from_grid(grid)
        questions += qs
        skipped += sk
    if not questions:
        raise ImportError_(
            "No questions found. The sheet needs a header row with “Question”, "
            "“Answer 1”, “Answer 2”… and a “Correct answer(s)” column — "
            "Kahoot!'s quiz spreadsheet or a converted post-game report both work.")
    return questions, skipped


def parse_quiz_csv(data: bytes) -> tuple[list[dict], list[str]]:
    """Importable questions from a .csv file — same header detection as the
    spreadsheet path, so Quizy's own CSV export and other games' CSV exports
    both round-trip. Raises ImportError_ when nothing can be imported."""
    import csv

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    if len(text) > MAX_CELLS * 10:
        raise ImportError_("That CSV file is too large to import.")
    grid = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]
    questions, skipped = _questions_from_grid(grid)
    if not questions:
        raise ImportError_(
            "No questions found. The CSV needs a header row with “Question”, "
            "“Answer 1”, “Answer 2”… and a “Correct answer” column.")
    return questions, skipped
