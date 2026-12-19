# /// script
# requires-python = ">=3.11"
# dependencies = ["PyMuPDF==1.27.2.3", "Markdown==3.11.2"]
# ///
"""Assemble an offline presentation from the saved aggregates and deck only."""

from base64 import b64encode
from html import escape
import json
from pathlib import Path
import re

import markdown
import pymupdf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(name):
    return json.loads((ROOT / name).read_bytes())


def embedded(raw):
    return b64encode(raw).decode("ascii")


def sections():
    # The saved timing, replay, incident and content tables preceding the stress appendix.
    results = (ROOT / "RESULTS.md").read_text(encoding="utf8").split("\n## Independent timing evidence")[0]
    clean = re.sub(r"<!--.*?-->", "", results, flags=re.S)
    clean = re.sub(r"!?\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = clean.replace("<br>", " / ")
    clean = re.sub(r"</?(?:details|summary|em|strong)>", "", clean)
    for block in clean.split("\n## ")[1:]:
        heading, body = block.strip().split("\n", 1)
        table = markdown.markdown(escape(body), extensions=["tables"])
        table = table.replace("<table>", '<div class="scroll" tabindex="0"><table>').replace("</table>", "</table></div>")
        yield heading, table


def main():
    first, continuation = read("evidence.json"), read("continuation.json")
    content = read("message_content.json")["analysis"]["groups"]["all"]
    data = {
        "canary": first["canary"],
        "series": [
            {
                label: {k: group[label][k] for k in ("sessions", "positives", "gaps", "point", "ci95")}
                for label in ("primary", "refined")
            }
            for group in (first["fresh"], continuation["second"], continuation["pooled"])
        ],
        "content": {k: content[k] for k in ("counts", "point", "ci95")},
    }
    for label in ("primary", "refined"):
        a, b, pooled = [row[label] for row in data["series"]]
        for key in ("sessions", "gaps", "positives"):
            if a[key] + b[key] != pooled[key]:
                raise ValueError(f"Inconsistent pooled {key}")
    template = (HERE / "template.html").read_text(encoding="utf8")
    with pymupdf.open(HERE / "Interleave.pdf") as pdf:
        if len(pdf) != 6:
            raise ValueError("Expected the six-slide pitch")
        pages = []
        for page in pdf:
            pix = page.get_pixmap(matrix=pymupdf.Matrix(1.8, 1.8), alpha=False)
            png = embedded(pix.tobytes("png"))
            label = escape(" ".join(page.get_text().split()), quote=True)
            pages.append(f'<img alt="{label}" src="data:image/png;base64,{png}" hidden>')
        cover = pdf[0].get_pixmap(matrix=pymupdf.Matrix(1.55, 1.55), clip=pymupdf.Rect(473, 55, 958, 462))
    licenses = []
    for token, folder, file in [("MONO", "ibmplexmono", "IBMPlexMono-Medium"), ("SANS", "manrope", "Manrope")]:
        directory = ROOT / "site" / "type" / folder
        template = template.replace("@@" + token + "@@", embedded((directory / (file + ".woff2")).read_bytes()))
        licenses.append((directory / "OFL.txt").read_text(encoding="utf8"))
    archive = list(sections())
    values = {
        "CANARY": first["canary"],
        "DASH": json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c"),
        "LICENSES": "\n".join(line.rstrip() for text in licenses for line in text.splitlines()),
        "SLIDES": "".join(pages),
        "WING": embedded(cover.tobytes("png")),
        "OPTIONS": "".join(f'<option value="{i}">{escape(title)}</option>' for i, (title, _) in enumerate(archive)),
        "TABLES": "".join(f'<article hidden><h2>{escape(title)}</h2>{html}</article>' for title, html in archive),
    }
    for key, value in values.items():
        template = template.replace("@@" + key + "@@", value)
    if re.search(r"@@[A-Z]+@@", template):
        raise ValueError("Unfilled pitch field")
    (HERE / "Interleave.html").write_text(template, encoding="utf8", newline="\n")
    print(f"Interleave.html | {len(data['series'])} cohorts | {len(archive)} result sections | {len(pages)} slides")


if __name__ == "__main__":
    main()
