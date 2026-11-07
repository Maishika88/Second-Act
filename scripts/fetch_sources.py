"""Download every source in sources/sources.csv and save its text word for word.

Run it from the project folder:

    python scripts/fetch_sources.py

What it does, for each row in sources/sources.csv:
1. Downloads the official page.
2. Keeps only the main content (drops menus, headers, footers and scripts).
3. Saves the text, unchanged, to sources/text/<id>.txt with a short header
   (title, publisher, link, page date, date we retrieved it).
4. Compares it with the last saved copy and reports NEW, SAME, CHANGED or FAILED.

Running it again later is the "refresh": CHANGED tells you an official page was
updated, so you can re-check the answers that rely on it.

Why word for word: Ontario Crown copyright lets us reuse the text for
non-commercial purposes only if we credit it and do not change it. We only tidy
spacing; we never reword, summarise or translate.
"""

from __future__ import annotations

import csv
import hashlib
import sys
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
SOURCES_CSV = ROOT / "sources" / "sources.csv"
TEXT_DIR = ROOT / "sources" / "text"

# A polite, honest name for our downloader, so site owners can see who is visiting.
HEADERS = {"User-Agent": "SecondAct-prototype/0.1 (Build Lab 2026, non-commercial)"}

# Page parts that are never the main content.
DROP_TAGS = ["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button", "svg"]

# Blocks of text we keep, in page order. Headings get a "## " prefix so the
# search step can tell which section a passage came from.
HEADINGS = {"h1", "h2", "h3", "h4"}
TEXT_BLOCKS = HEADINGS | {"p", "li", "dt", "dd", "th", "td", "caption", "blockquote"}

HEADER_END = "---"


def extract_main_text(html: str) -> str:
    """Return the main content of a page as plain text, one block per line."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(DROP_TAGS):
        tag.decompose()

    main = soup.find("main") or soup.find(attrs={"role": "main"}) or soup.body or soup

    lines: list[str] = []
    for block in main.find_all(TEXT_BLOCKS):
        # Skip a block that sits inside another kept block (for example a <p>
        # inside an <li>), so the same words are not saved twice.
        if block.find_parent(TEXT_BLOCKS):
            continue
        text = " ".join(block.get_text(" ").split())  # tidy spacing only
        if not text:
            continue
        lines.append(f"## {text}" if block.name in HEADINGS else text)
    return "\n".join(lines)


def body_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_saved_body(path: Path) -> str | None:
    """Return the text below the header of a saved file, or None if there is none."""
    if not path.exists():
        return None
    content = path.read_text(encoding="utf-8")
    _, _, body = content.partition(f"\n{HEADER_END}\n")
    return body.strip()


def build_file(row: dict, body: str, retrieved: str) -> str:
    header = [
        f"id: {row['id']}",
        f"title: {row['title']}",
        f"publisher: {row['publisher']}",
        f"url: {row['url']}",
        f"page_updated: {row['page_updated'] or 'not shown'}",
        f"retrieved: {retrieved}",
        f"licence: {row['licence']}",
        HEADER_END,
    ]
    return "\n".join(header) + "\n" + body + "\n"


def fetch_one(row: dict, retrieved: str) -> str:
    """Download and save one source. Returns NEW, SAME, CHANGED or FAILED: <reason>."""
    try:
        response = requests.get(row["url"], headers=HEADERS, timeout=30)
        response.raise_for_status()
    except requests.RequestException as error:
        return f"FAILED: {error}"

    body = extract_main_text(response.text)
    if len(body.split()) < 50:
        return "FAILED: page had almost no text (it may need a browser or have moved)"

    path = TEXT_DIR / f"{row['id']}.txt"
    old_body = read_saved_body(path)
    # Always rewrite, so "retrieved" is the last date we checked the page.
    path.write_text(build_file(row, body, retrieved), encoding="utf-8")
    if old_body is None:
        return "NEW"
    return "SAME" if body_hash(old_body) == body_hash(body) else "CHANGED"


def main() -> int:
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    retrieved = date.today().isoformat()
    with SOURCES_CSV.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    failures = 0
    for row in rows:
        result = fetch_one(row, retrieved)
        failures += result.startswith("FAILED")
        print(f"{row['id']:<36} {result}")

    print(f"\n{len(rows) - failures} of {len(rows)} sources saved in {TEXT_DIR.relative_to(ROOT)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
