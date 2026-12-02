"""Every intake question, written as plain data.

Why data and not code: the wording, the buttons and the order all live here in
one list. To change a question, edit its text below; the screen (app.py) and
the flow logic (intake/flow.py) read this list and never need to change.

The order follows the intake doc's four "chapters":
1. Hello  2. Where you are  3. What you bring  4. What you want, and what's in the way

Each Question has:
- key:      a short name the answer is saved under in her profile
- chapter:  which of the 4 chapters it belongs to (for the "2 of 4" progress line)
- text:     the question as she sees it
- options:  the buttons; an empty list means she types her answer
- multi:    True if she can pick more than one button ("select all that apply")
- why:      an optional short reason shown under the question
- help:     an optional "What does this mean?" note, shown in a fold-out box
- show_if:  which situation(s) the question is for; None means everyone
- also_if:  an extra condition on an earlier answer, e.g. ask "same sector?" only if she is working
- label:    the short name used in the summary ("Did I get that right?")
- fact:     for the one "early useful fact" step: which saved passage to show
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Always offered, so she is never stuck (the "no dead ends" rule).
RATHER_NOT_SAY = "I'd rather not say"
OTHER = "Other"

# The buttons for question 2, and the short situation names used in the code.
# The names match the "situations" column in sources/sources.csv.
SITUATIONS = {
    "Returning after parental leave": "parental",
    "Looking for jobs as a newcomer to Canada": "newcomer",
    "Returning after caring for a family member": "caregiving",
    OTHER: "other",
}

CHAPTERS = {
    1: "Hello",
    2: "Where you are",
    3: "What you bring",
    4: "What you want, and what's in the way",
}

WORK_ELIGIBILITY_HELP = """\
- **Canadian citizens and permanent residents:** "Canadian citizens and permanent residents have the right to live or seek work anywhere in Canada." Source: [Department of Justice, The rights and freedoms the Charter protects](https://justice.canada.ca/eng/csj-sjc/rfc-dlc/ccrf-ccdl/rfcp-cdlp.html), modified 2026-04-17.
- **Work permit holders:** "Most work permits are tied to a specific employer." An open work permit "allows you to work for any employer in Canada", with some listed exceptions. Source: [IRCC Help Centre, Does my work permit allow me to work for any employer in Canada?](https://ircc.canada.ca/english/helpcentre/answer.asp?qnum=165&top=17), modified 2026-11-03.
- **Anyone else, or not sure:** IRCC's tool shows whether you need a work permit or are exempt: [Do you need a work permit to work in Canada?](https://www.canada.ca/en/immigration-refugees-citizenship/services/work-canada/permit/temporary/need-work-permit-work.html), modified 2026-05-25.

This is general information, not immigration advice. Your permit or IRCC has the final word.
"""


@dataclass
class Question:
    key: str
    chapter: int
    text: str
    label: str
    options: list[str] = field(default_factory=list)
    multi: bool = False
    why: str = ""
    help: str = ""
    placeholder: str = ""
    show_if: tuple[str, ...] | None = None
    also_if: tuple[str, str] | None = None  # (earlier question key, answer it must include)
    fact: tuple[str, str] | None = None  # (source id, section heading) of a saved passage

    @property
    def is_fact(self) -> bool:
        return self.fact is not None

    @property
    def is_text(self) -> bool:
        return not self.options and not self.is_fact


QUESTIONS: list[Question] = [
    # ---- Chapter 1: Hello ----
    Question(
        key="name",
        chapter=1,
        label="Name",
        text=(
            "Hi, I'm Second Act. I help women in Ontario get back into work, or into work "
            "that fits their experience. You can skip any question. "
            "What would you like me to call you?"
        ),
        why="A first name or a nickname is plenty. I only use it while this tab is open.",
        placeholder="First name",
    ),
    # ---- Chapter 2: Where you are ----
    Question(
        key="situation",
        chapter=2,
        label="Situation",
        text="Which of these sounds most like you right now?",
        options=list(SITUATIONS),
    ),
    Question(
        key="situation_other",
        chapter=2,
        label="In your words",
        text="Could you tell me about it in a sentence?",
        show_if=("other",),
        placeholder="For example: I'm going back to school part time and want work that fits around it",
    ),
    Question(
        key="time_away",
        chapter=2,
        label="Time away",
        text="Roughly how long have you been away from paid work, or working below your experience?",
        options=["Under 1 year", "1 to 3 years", "More than 3 years", "Still on leave"],
    ),
    # Parental leave follow-ups
    Question(
        key="same_employer",
        chapter=2,
        label="Going back to",
        text="Are you going back to the same employer, or looking for something new?",
        options=["Same employer", "Something new", "Not sure yet"],
        show_if=("parental",),
    ),
    Question(
        key="return_when",
        chapter=2,
        label="Back to work",
        text="When do you plan to go back to work?",
        options=["Within a month", "1 to 3 months", "More than 3 months", "Not decided yet"],
        why="Your plan's first steps depend on how much time you have before you go back.",
        show_if=("parental",),
    ),
    Question(
        key="ei_benefits",
        chapter=2,
        label="EI benefits",
        text="Are you getting EI maternity or parental benefits now, or planning to?",
        options=["Yes", "No", "Not sure"],
        why="So I can point you to the right Service Canada pages. I won't judge whether you qualify.",
        show_if=("parental",),
    ),
    Question(
        key="child_under_6",
        chapter=2,
        label="Child under 6",
        text="Is your child under 6?",
        options=["Yes", "No"],
        why="Ontario has reduced child care fees for children under 6.",
        show_if=("parental",),
    ),
    # Newcomer follow-ups
    Question(
        key="work_eligible",
        chapter=2,
        label="Eligible to work in Canada",
        text="To point you to the right programs: are you eligible to work in Canada?",
        options=["Yes", "Not yet", "Not sure"],
        why="I won't ask which status you have.",
        help=WORK_ELIGIBILITY_HELP,
        show_if=("newcomer",),
    ),
    Question(
        key="job_goal",
        chapter=2,
        label="Looking for",
        text="Are you looking for your first job in Canada, or a job that matches your skills and experience?",
        options=["My first job in Canada", "A job that matches my experience", OTHER],
        show_if=("newcomer",),
    ),
    Question(
        key="regulated",
        chapter=2,
        label="Regulated profession",
        text=(
            "Is your profession or trade regulated in Ontario, for example nursing, "
            "engineering, teaching or an electrician?"
        ),
        options=["Yes", "No", "Not sure"],
        show_if=("newcomer",),
    ),
    Question(
        key="working_now",
        chapter=2,
        label="Working now",
        text="Are you working now?",
        options=["Not working", "Working, but below my experience", "Studying"],
        show_if=("newcomer",),
    ),
    Question(
        key="same_sector",
        chapter=2,
        label="Same sector",
        text="Is your job in the same sector you want to be in?",
        options=["Yes", "No", "Partly"],
        show_if=("newcomer",),
        also_if=("working_now", "Working, but below my experience"),
    ),
    # Caregiving follow-ups
    Question(
        key="still_caring",
        chapter=2,
        label="Caring now",
        text="Are you still caring for someone, or has that ended?",
        options=["Still caring", "It has ended"],
        show_if=("caregiving",),
    ),
    Question(
        key="open_to_training",
        chapter=2,
        label="Open to training",
        text="Would you consider training for a new field?",
        options=["Yes", "Maybe", "No"],
        show_if=("caregiving",),
    ),
    # The early useful fact: one real passage from our sources, word for word,
    # with its citation, so she sees straight away that this is worth her time.
    Question(
        key="fact_parental",
        chapter=2,
        label="",
        text="Here's one thing worth knowing now, from Ontario's official guide:",
        show_if=("parental",),
        fact=("esa-parental-leave", "The right to reinstatement"),
    ),
    Question(
        key="fact_newcomer",
        chapter=2,
        label="",
        text="Here's one thing worth knowing now, from Ontario's official guide:",
        show_if=("newcomer",),
        fact=("esa-job-postings", "Canadian experience requirements"),
    ),
    Question(
        key="fact_caregiving_still",
        chapter=2,
        label="",
        text="Here's one thing worth knowing now, from Ontario's official guide:",
        show_if=("caregiving",),
        also_if=("still_caring", "Still caring"),
        fact=("esa-caregiver-leave", "ESA guide: Family caregiver leave"),
    ),
    Question(
        key="fact_caregiving_ended",
        chapter=2,
        label="",
        text="Here's one thing worth knowing now, from Ontario's official page:",
        show_if=("caregiving",),
        also_if=("still_caring", "It has ended"),
        fact=("better-jobs-ontario", "Overview"),
    ),
    # ---- Chapter 3: What you bring ----
    Question(
        key="field",
        chapter=3,
        label="Field",
        text="Now a bit about your strengths. What is your field of expertise?",
        placeholder="For example: accounting, early childhood education, software testing",
    ),
    Question(
        key="experience",
        chapter=3,
        label="Experience",
        text="How many years of experience do you have in it?",
        options=["Less than 2", "2 to 5", "6 to 10", "More than 10"],
    ),
    # ---- Chapter 4: What you want, and what's in the way ----
    Question(
        key="goals",
        chapter=4,
        label="What would help most",
        text="What would help you most right now? Pick all that apply.",
        options=[
            "Finding a job",
            "Feeling more confident",
            "Building skills",
            "Knowing my rights and benefits",
            "Not sure yet",
            OTHER,
        ],
        multi=True,
    ),
    Question(
        key="challenges",
        chapter=4,
        label="Major challenges",
        text="What are your major challenges? Pick all that apply.",
        options=[
            "Childcare",
            "Caring duties",
            "Hours I can work",
            "Cost of training",
            "Language",
            "Canadian experience",
            "Credential recognition",
            "Confidence",
            OTHER,
        ],
        multi=True,
    ),
    Question(
        key="city",
        chapter=4,
        label="City",
        text="Last one. Which city or town in Ontario are you in?",
        why="Optional, so I can suggest services near you. City or town is enough; please don't add a house or unit number.",
        placeholder="For example: Mississauga",
    ),
]

BY_KEY = {q.key: q for q in QUESTIONS}
