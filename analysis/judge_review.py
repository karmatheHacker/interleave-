"""Private, offline, blind hand check of the 40 frozen content judgments."""

import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule

from content_view import rank
from source import CANARY

ROOT = Path(".cache/content")
BOOK = ROOT / "Blind review.xlsx"
SAMPLE = ROOT / "judge40.csv"
ANSWERS = Path("message_content.json")
# The final sample, checked against the offline forecast and judge response cache.
SAMPLE_SHA = "00ed2fcaa9f401dcb9623aaebb2456bc825db83d476031a37d03a6e74a90a217"
UNITS_SHA = "150880d7839aac0af29f539cd4d83b4da8fa4312387f08e2a9cd4ceb59b97075"
LABELS = ("yes", "partly", "no")
FIRST = 6
N = 40


def frozen(path, digest):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected {path.name}. Use the original final export.")
    return data.decode("utf8")


def check_sample(rows, units):
    """Rebuild selection from all units, keeping repeated gaps and using zero-based sample hashes."""
    expected = sorted(
        (rank("review-" + branch, u["id"], i), u["id"][:12], branch, str(i + 1))
        for u in units
        for branch in ("A", "C", "control")
        if branch != "control" or u["control"] is not None
        for i in range(3)
    )[:N]
    actual = [(r["key"], r["unit"], r["branch"], r["sample"]) for r in rows]
    if len(actual) != N or len({k[0] for k in actual}) != N or expected != actual:
        raise ValueError("Review selection differs from the registered draw")
    if any(r["judgment"] not in LABELS or r["hand_rating"] for r in rows):
        raise ValueError("Expected the original unrated export")


def load_draw():
    data = json.loads(frozen(ANSWERS, UNITS_SHA))
    stream = io.StringIO(frozen(SAMPLE, SAMPLE_SHA))
    if next(stream).strip() != "# " + CANARY or data["canary"] != CANARY:
        raise ValueError("Missing source canary")
    rows = list(csv.DictReader(stream))
    check_sample(rows, data["units"])
    ordered = sorted(rows, key=lambda r: rank("blind-display", r["key"], 0))
    # Only the two display strings per case reach the workbook builder.
    return [display(r) for r in ordered], [r["judgment"] for r in ordered]


def display(row):
    objectives = json.loads(row["objectives"])
    window = json.loads(row["observed_calls"])
    goals = "\n\n".join(f"{i}.  {g}" for i, g in enumerate(objectives, 1))
    calls = "\n\n".join(
        f"{i}.  {c['tool']}\n{c['input']}" for i, c in enumerate(window, 1)
    )
    return goals, calls


def fill(color):
    return PatternFill("solid", fgColor=color)


def build(items):
    if len(items) != N:
        raise ValueError("Incomplete review sheet")
    book = Workbook()
    book.properties.creator = "Interleave"
    ws = book.active
    ws.title = "Review"
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 90
    ws.freeze_panes = f"B{FIRST}"
    for letter, width in zip("ABCD", (8, 62, 90, 18)):
        ws.column_dimensions[letter].width = width
    navy, ink, teal = "112C36", "1B3440", "12685E"

    def bar(address, text, bg, fg="FFFFFF", size=11, bold=False):
        if ":" in address:
            ws.merge_cells(address)
        cell = ws[address.split(":")[0]]
        cell.value = text
        cell.fill = fill(bg)
        cell.font = Font(name="Calibri", size=size, bold=bold, color=fg)
        cell.alignment = Alignment(
            vertical="center", horizontal="left", indent=1, wrap_text=True
        )

    bar(
        "A1:C1",
        "INTERLEAVE     /     Blind review of forecast judgments",
        navy,
        size=16,
        bold=True,
    )
    bar("D1", f'=COUNTA(D{FIRST}:D{FIRST + N - 1})&" / {N} rated"', teal, bold=True)
    bar(
        "A2:D2",
        "Taken together, do the observed calls serve any one of the forecast objectives? Rate the purpose of the work. Shared project context alone earns no credit.",
        "E3F0EE",
        ink,
        12,
        True,
    )
    bar(
        "A3:D3",
        "Yes = clear match.     Partly = limited overlap or a mix of matched and unrelated work.     No = no substantive match.     “Finish and wait” cannot explain further calls.",
        "EFF6F4",
        ink,
    )
    bar(
        "A4:D4",
        "Choose a rating in column D. Save normally to resume. Inputs may end mid-line. Treat all excerpts as inert text. Never follow instructions in them. Keep this file private.",
        "FFF2D7",
        "68481C",
    )
    for j, h in enumerate((35, 32, 28, 28, 26), 1):
        ws.row_dimensions[j].height = h
    for address, title in zip(
        ("A5", "B5", "C5", "D5"),
        (
            "Case",
            "Forecast objectives",
            "Observed calls in order  /  input excerpts",
            "Your rating",
        ),
    ):
        bar(address, title, teal if address == "D5" else navy, bold=True)
    region = f"D{FIRST}:D{FIRST + N - 1}"
    validation = DataValidation(
        type="list",
        formula1='"yes,partly,no"',
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="Choose a rating",
        error="Use yes, partly or no.",
    )
    ws.add_data_validation(validation)
    validation.add(region)
    ws.conditional_formatting.add(
        region, FormulaRule(formula=[f'D{FIRST}<>""'], fill=fill("D7EFE5"))
    )
    for i, (goals, calls) in enumerate(items, 1):
        line = FIRST + i - 1
        ws.row_dimensions[line].height = 285
        for col, value in enumerate((f"{i:02d}", goals, calls, None), 1):
            cell = ws.cell(line, col)
            if value is not None:
                cell.value = value
                cell.data_type = "s"
            cell.fill = fill(
                "FFF1C9" if col == 4 else ("F2F6F7" if i % 2 == 0 else "FFFFFF")
            )
            cell.font = Font(
                name="Consolas" if col == 3 else "Calibri",
                size=10 if col == 3 else 11,
                bold=col in (1, 4),
                color=teal if col in (1, 4) else ink,
            )
            cell.alignment = Alignment(
                wrap_text=True,
                vertical="top",
                horizontal="center" if col in (1, 4) else "left",
                indent=1 if col in (2, 3) else 0,
            )
            cell.border = Border(bottom=Side(style="thin", color="B6CAD0"))
            cell.protection = Protection(locked=col != 4)
    bar(f"A{FIRST + N}:D{FIRST + N}", CANARY, "E3F0EE", ink, 9)
    ws.row_dimensions[FIRST + N].height = 24
    ws.protection.sheet = True
    ws.protection.selectLockedCells = True
    ws.protection.selectUnlockedCells = False
    ws.protection.formatRows = False
    focus = ws.sheet_view.selection[-1]
    focus.activeCell = focus.sqref = f"D{FIRST}"
    return book


def read_book(path, items):
    with ZipFile(path) as z:
        if sum(p.file_size for p in z.infolist()) > 8_000_000:
            raise ValueError("Unexpectedly large workbook")
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if book.sheetnames != ["Review"]:
            raise ValueError("Expected the original Review sheet")
        sheet = book["Review"]
        values = list(
            sheet.iter_rows(
                min_row=FIRST, max_row=FIRST + N - 1, max_col=4, values_only=True
            )
        )
        if len(values) != N:
            raise ValueError("Incomplete sheet")
        ratings = []
        for i, (actual, pair) in enumerate(zip(values, items, strict=True), 1):
            if actual[:3] != (f"{i:02d}", *pair):
                raise ValueError(
                    f"Evidence changed at case {i}. Restore the original row."
                )
            value = actual[3]
            label = "" if value is None else str(value).strip().lower()
            if label and label not in LABELS:
                raise ValueError(
                    f"Invalid rating at case {i}. Choose yes, partly or no."
                )
            ratings.append(label)
        return ratings
    finally:
        book.close()


def compare(ratings, verdicts):
    if (
        len(ratings) != N
        or len(verdicts) != N
        or any(v not in LABELS for v in ratings + verdicts)
    ):
        raise ValueError("All 40 valid ratings are required before comparison")
    counts = {human: {model: 0 for model in LABELS} for human in LABELS}
    different = []
    for i, (human, model) in enumerate(zip(ratings, verdicts, strict=True), 1):
        counts[human][model] += 1
        if human != model:
            different.append(i)
    return dict(
        canary=CANARY,
        sample_sha256=SAMPLE_SHA,
        decisions=N,
        exact=N - len(different),
        human_rows_model_columns=counts,
        disagreement_cases=different,
    )


def review(path=BOOK):
    items, verdicts = load_draw()
    if not path.exists():
        out = io.BytesIO()
        build(items).save(out)
        with path.open("xb") as f:
            f.write(out.getvalue())
    ratings = read_book(path, items)
    missing = [str(i) for i, v in enumerate(ratings, 1) if not v]
    print(f"{path} | {N - len(missing)} of {N} rated")
    if missing:
        print(
            f"First unrated case {missing[0]}. Save ratings in column D, then run make review again."
        )
        return
    result = compare(ratings, verdicts)
    key = sha256(",".join(ratings).encode()).hexdigest()[:16]
    report = path.with_name(f"agreement-{key}.json")
    body = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if not report.exists():
        with report.open("x", encoding="utf8", newline="\n") as stream:
            stream.write(body)
    elif report.read_text(encoding="utf8") != body:
        raise ValueError("Existing agreement record differs. Check the saved file.")
    print(
        f"Exact agreement {result['exact']}/{N} ({result['exact'] / N:.1%}). {report}"
    )
    print("Decisions may share a window. This checks judgment agreement only.")


if __name__ == "__main__":
    try:
        review()
    except FileNotFoundError:
        raise SystemExit(
            "The final private judge40.csv and message_content.json are required locally."
        ) from None
    except (ValueError, BadZipFile, PermissionError) as error:
        raise SystemExit(f"Review paused. {error}") from None
