# Sources

The official Ontario and Canada pages that Second Act answers from.

- `sources.csv` lists all 17 sources: id, title, publisher, link, the date the page says it was updated, licence, which situations it helps with, and notes.
- `text/` holds each page's main text, saved word for word by `scripts/fetch_sources.py`. Each file starts with a short header (title, link, page date, the date we retrieved it), then `---`, then the text.

## Getting or refreshing the text

From the project folder, with the virtual environment active:

    python scripts/fetch_sources.py

Each source is reported as NEW, SAME, CHANGED or FAILED. CHANGED means the official page was updated since our last copy, so re-check any answers that rely on it.

## Rules

- Primary, official sources only. Nothing made up, nothing unverified.
- Text is stored exactly as published (Ontario Crown copyright allows non-commercial reuse with credit and no changes). We only tidy spacing.
- Every answer cites the source title, link and dates.
- Job Bank trend analysis is used as a live lookup, not saved here, because it changes often.
