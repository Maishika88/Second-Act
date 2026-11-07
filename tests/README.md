# Tests

Run all tests from the project folder:

    python -m unittest discover tests

`test_rag.py` checks that the fetch script keeps only the main text word for word, that search finds the right source and says "not covered" for unrelated questions, and that `sources/sources.csv` lists all 17 sources. It uses sample files in `fixtures/`, so it needs no internet.

Saved test questions with expected answers (for measuring answer accuracy) will be added here too.
