"""Everyday words -> the words official pages use.

Women won't ask in government language. She says "daycare", the page says
"child care"; she says "my sick father", the page says "family member with a
serious medical condition". Keyword search only matches exact words, so before
searching we ADD the official words to her question (her own words stay too).

How to edit: each key is one everyday word (lowercase). Its value is the extra
words to search for. Keep entries general (true for any question), not tuned to
one test question, and re-run `python -m rag.evaluate` after any change.
"""

GLOSSARY = {
    # Family and care
    "daycare": "child care",
    "childcare": "child care",
    "kids": "children child",
    "kid": "child",
    "baby": "child birth",
    "mom": "family member parent",
    "mother": "family member parent",
    "dad": "family member parent",
    "father": "family member parent",
    "husband": "spouse",
    "wife": "spouse",
    "partner": "spouse",
    "sick": "ill serious medical condition",
    "illness": "ill serious medical condition",
    "maternity": "pregnancy",
    # Money
    "salary": "compensation wage pay",
    "wages": "wage compensation",
    "paid": "pay wage",
    "pay": "benefit earnings",
    "money": "financial funding",
    # Work
    "boss": "employer",
    "fired": "terminated termination",
    "job": "employment",
    "promote": "promotion",
    "promoted": "promotion",
    "unemployed": "unemployment laid off",
    # Training and credentials
    "retraining": "training skills",
    "retrain": "training skills",
    "course": "training program",
    "courses": "training programs",
    "upgrade": "upskill training",
    "licensed": "license licensing certification",
    "licence": "license licensing",
    "license": "licensing certification",
    "abroad": "international internationally",
    "foreign": "international internationally",
    "overseas": "international internationally",
}
