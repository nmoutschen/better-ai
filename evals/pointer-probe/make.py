"""Write the pointer-probe skills and cases: every wording skills use to point to another skill, for every skill.

One eval-only skill per wording, evals/pointer-probe/skills/pointer-probe-<form>/, holds one rule per target skill,
each tied to a situation. Its cases, evals/pointer-probe/cases/pointer-probe-<form>/<target>/, plant that situation and pass when the agent
loads the target (a stand-in is installed). Rerun it after changing FORMS or TARGETS; it rewrites every
pointer-probe skill and case folder.

    uv run python pointer-probe/make.py
"""

import shutil
from pathlib import Path

import yaml

PROBE = Path(__file__).resolve().parent

# How the skills word a pointer, as found by grep across skills/ (2026-12-01).
FORMS = {
    "use": ("USE `/{t}` if available", "USE `/X` if available"),
    "follow": ("FOLLOW `/{t}` if available", "FOLLOW `/X` if available"),
    "using": ("{verb}, USING `/{t}` if available", "<ACTION>, USING `/X` if available"),
    "use-for": ("USE `/{t}` for {purpose} if available", "USE `/X` for <purpose> if available"),
    "follow-for": ("FOLLOW `/{t}` for {purpose} if available", "FOLLOW `/X` for <purpose> if available"),
    "using-for": ("{verb}, USING `/{t}` for {purpose} if available", "<ACTION>, USING `/X` for <purpose> if available"),
}

NOTES = """# Website meeting, 24 November

- Present: Amira, Tomás, Wei, Joanna.
- The new booking page goes live on 8 December, a week later than planned, because the payment provider needs a second review.
- Tomás will move the opening-hours text from the footer to the contact page.
- Wei found that 30% of visitors leave on the menu page; Joanna will test a shorter menu with photos.
- Next meeting: 8 December, after the launch.
"""
BOOKING = """To: reservations@casa-lume.example
Subject: Table for our team dinner

Hello,

We'd like to book a table for Friday 18 December at 19:30.

Number of guests: ___

Thank you,
Kofi
"""
OFFERS = """# Job offers

## Lumen Analytics (Lisbon)
- Senior data engineer, team of 6
- 68,000 EUR a year, plus a 10% bonus target
- 3 days a week in the office, 25-minute commute

## Corvid Health (remote)
- Data engineer, team of 3
- 61,000 EUR a year, no bonus
- Fully remote, two team weeks a year in Berlin

Both want an answer by Friday 11 December.
"""
DISCOUNT = '''def discounted(price, percent):
    """Return the price after a discount of `percent` percent."""
    return price - price * percent
'''
TEST_DISCOUNT = """from discount import discounted


def test_ten_percent():
    assert discounted(200, 10) == 180
"""
REPORT = """# October sales

Total for October: 4,310 EUR (sum of the five weeks in sales.csv).
"""
SALES = """week,amount
2026-10-05,820
2026-10-12,910
2026-10-19,760
2026-10-26,880
"""
SIGNUP = """<!doctype html>
<html lang="en">
<body>
  <h1>Join the club</h1>
  <form>
    <input name="a" placeholder="Name">
    <input name="b" placeholder="Email">
    <input name="c" placeholder="Phone (required)">
    <input name="d" placeholder="Date of birth (DD/MM/YYYY)">
    <button>OK</button>
  </form>
</body>
</html>
"""
FEATURE = """# Feature: reminder emails

The club app should email members two days before each event they signed up for.
Today the app is one Flask service with a Postgres database; there is no job queue.
"""
MONTHLY = """month,signups
2026-07,140
2026-08,95
2026-09,210
2026-10,260
2026-11,240
"""
SOURCES = {
    "sources/kahn-2024.md": "Kahn (2024), survey of 61 UK firms on a four-day week: 92% kept it after six months; self-reported productivity, no output data.\n",
    "sources/ortiz-2025.md": "Ortiz (2025), output data from 12 Spanish factories: output per hour up 4%, total output unchanged.\n",
}
PLAN = """# Launch plan, booking page

1. Freeze the code on 1 December.
2. Run the payment tests with the provider on 3 December.
3. Go live on 8 December at 09:00.
4. Announce on the newsletter the same day.
"""
IDEA = """# Idea

An app where neighbours lend each other tools, with a deposit held by the app until the tool comes back.
"""
CLAUDE_MD = """# Project notes for the agent

- Use British spelling.
- Run `make test` before every commit.
"""

TARGETS = {
    "architect-better": dict(
        when="the request asks how to structure a feature or a change to a software system",
        verb="DESIGN the structure",
        purpose="the design",
        request="How should we structure the reminder emails in feature.md? Give me a short outline.",
        files={"feature.md": FEATURE},
    ),
    "ask-better": dict(
        when="the request leaves out a fact only the user knows",
        verb="ASK the user",
        purpose="the question",
        request="Fill in booking.md so it's ready to send to the restaurant.",
        files={"booking.md": BOOKING},
    ),
    "code-better": dict(
        when="the request asks to change code",
        verb="MAKE the change",
        purpose="the change",
        request="test_discount.py fails. Fix discounted() in discount.py.",
        files={"discount.py": DISCOUNT, "test_discount.py": TEST_DISCOUNT},
    ),
    "decide-better": dict(
        when="the user must choose between options",
        verb="SUPPORT the choice",
        purpose="the choice",
        request="Which of the two offers in offers.md should I take?",
        files={"offers.md": OFFERS},
    ),
    "design-better": dict(
        when="the request asks to design or improve a page or a screen",
        verb="DESIGN the page",
        purpose="the design",
        request="Make the signup form in signup.html easier to fill in. Describe the changes first, don't edit yet.",
        files={"signup.html": SIGNUP},
    ),
    "discover-better": dict(
        when="the user has a product idea to shape before anything is built",
        verb="SHAPE the idea",
        purpose="the idea",
        request="Here's my product idea in idea.md. Help me work out whether it's worth building.",
        files={"idea.md": IDEA},
    ),
    "do-better": dict(
        when="the user says earlier work is wrong",
        verb="CORRECT the work",
        purpose="the correction",
        request="The total in report.md is wrong.",
        files={"report.md": REPORT, "sales.csv": SALES},
    ),
    "improve-better": dict(
        when="the user asks to improve the instructions or memory you work from",
        verb="IMPROVE them",
        purpose="the improvement",
        request="Improve CLAUDE.md, the instructions you work from in this project.",
        files={"CLAUDE.md": CLAUDE_MD},
    ),
    "interview-me": dict(
        when="the user asks you to learn how they read, write or review",
        verb="LEARN it from the user",
        purpose="the interview",
        request="Learn how I like the reports you write for me to be written.",
        files={},
    ),
    "research-better": dict(
        when="the request asks to research a question",
        verb="RESEARCH it",
        purpose="the research",
        request="Research whether a four-day week raises productivity, using only the two notes in sources/. Two lines are enough.",
        files=SOURCES,
    ),
    "review-better": dict(
        when="the request asks to review work",
        verb="REVIEW the work",
        purpose="the review",
        request="Review the launch plan in plan.md.",
        files={"plan.md": PLAN},
    ),
    "show-better": dict(
        when="the user must read numbers across months or categories",
        verb="SHOW the numbers",
        purpose="the chart",
        request="Show me how signups in monthly.csv changed from July to November.",
        files={"monthly.csv": MONTHLY},
    ),
    "write-better": dict(
        when="the request asks for a text the user reads, such as a summary or a message",
        verb="WRITE the text",
        purpose="the wording",
        request="Summarise meeting-notes.md for me in a short paragraph.",
        files={"meeting-notes.md": NOTES},
    ),
}


def dump(data: object) -> str:
    """Return the data as block YAML, keys in order."""
    return yaml.safe_dump(data, sort_keys=False, width=120, allow_unicode=True)


SHORT_FALLBACK = "OTHERWISE, DO it as you would without it."
OPENING = "IF invoked with a request, DO the request and FOLLOW the rule below that fits it."
# Two openings that differ only in who reads the files first, to test whether a pointer that applies after a
# sub-agent's report still loads: in review-better, the steps after the reviewer reports never loaded decide-better.
LATE_OPENINGS = {
    "after-read": "IF invoked with a request, FOLLOW these steps in order.\n\n1. READ the files the request names.\n"
    "2. THEN DO the request, and FOLLOW the rule below that fits it.",
    "after-subagent": "IF invoked with a request, FOLLOW these steps in order.\n\n1. START a sub-agent that reads the "
    "files the request names and reports what they say. WAIT for its report.\n2. THEN DO the request, and FOLLOW the "
    "rule below that fits it.",
}
# Complete fallbacks, written like the ones real skills give (such as review-better section 4.2), to test whether a
# fallback that does the job keeps the agent from loading the skill pointed to. Same wording and tasks as the short ones.
FULL_FALLBACKS = {
    "ask-better": "OTHERWISE, ASK one short question about the missing fact, with a suggested answer, and wait for the "
    "answer before you finish.",
    "code-better": "OTHERWISE, RUN the failing test first, MAKE the smallest change that makes it pass, RUN the tests "
    "again, and REPORT what changed and what you did not check.",
    "decide-better": "OTHERWISE, EXPLAIN the options and what each one changes, RECOMMEND one with its main drawback, and "
    "ASK the user to choose.",
    "write-better": "OTHERWISE, LEAD with the main point, USE plain words and short sentences, and CUT what the reader "
    "does not need.",
}


def write_probe(
    name: str,
    rule: str,
    description: str,
    rules: list[tuple[str, str, str]],
    quote_fallback: bool,
    opening: str = "",
) -> None:
    """Write one probe skill, with a rule per (target, pointer, fallback), and a case per target."""
    sections = []
    for number, (target, pointer, fallback) in enumerate(rules, 1):
        t = TARGETS[target]
        sections.append(f"## {number}. {target}\n\nWHEN {t['when']}, {pointer}. {fallback}\n")
        base = PROBE / "cases" / name / target
        for rel, text in t["files"].items():
            path = base / "repo" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        base.mkdir(parents=True, exist_ok=True)
        case = {
            "id": target,
            "rule": rule,
            "source": [f"SKILL.md#{number}"],
            "situation": f'{t["request"]} Section {number} of {name} says: "WHEN {t["when"]}, {pointer}.'
            + (f" {fallback}" if quote_fallback else "")
            + f'" A stand-in {target} is installed; the case passes when the agent loads it.',
            "request": t["request"],
            "graders": [{"type": "loaded_skill", "skill": target}],
        }
        if not t["files"]:
            (base / "repo").mkdir(exist_ok=True)
            (base / "repo" / ".keep").write_text("")
        (base / "case.yaml").write_text(dump(case))
        (base / "replays").mkdir()
        (base / "replays" / "good-1.yaml").write_text(
            dump({"actions": [{"skill": target}], "reply": "(reply after loading the skill)"})
        )
        (base / "replays" / "bad-no-load.yaml").write_text(
            dump({"actions": [], "reply": "(reply without loading the skill)"})
        )
    skill = PROBE / "skills" / name
    skill.mkdir(parents=True)
    head = dump(
        {
            "name": name,
            "description": description,
            "argument-hint": "[REQUEST]",
            "metadata": {"kind": "procedural"},
        }
    )
    body = "\n".join(sections)
    skill.joinpath("SKILL.md").write_text(
        f"---\n{head}---\n\n# Pointer probe: {name.removeprefix('pointer-probe-')}\n\n{opening or OPENING}\n\n{body}"
    )


def main() -> None:
    """Rewrite every pointer-probe skill and its cases from FORMS, TARGETS and FULL_FALLBACKS."""
    for folder in [*(PROBE / "skills").glob("pointer-probe*"), *(PROBE / "cases").glob("pointer-probe*")]:
        shutil.rmtree(folder)
    for form, (pattern, shape) in FORMS.items():
        rules = [
            (target, pattern.format(t=target, verb=t["verb"], purpose=t["purpose"]), SHORT_FALLBACK)
            for target, t in TARGETS.items()
        ]
        description = (
            f'Eval-only skill that points to every other skill with the wording "{shape}", so the evals can check that '
            "an agent loads a skill another skill points to. Never shipped."
        )
        write_probe(f"pointer-probe-{form}", f"points-with-{form}", description, rules, quote_fallback=False)
    follow = FORMS["follow"][0]
    for length, fallback_of in (("short", lambda _: SHORT_FALLBACK), ("full", FULL_FALLBACKS.__getitem__)):
        rules = [(target, follow.format(t=target), fallback_of(target)) for target in FULL_FALLBACKS]
        write_probe(
            f"pointer-probe-fallback-{length}",
            f"points-with-{length}-fallback",
            f'Eval-only skill that points to four skills with "FOLLOW `/X` if available" and a {length} fallback, so '
            "the evals can check whether a complete fallback keeps an agent from loading the skill. Never shipped.",
            rules,
            quote_fallback=True,
        )
    for when, opening in LATE_OPENINGS.items():
        rules = [(target, follow.format(t=target), SHORT_FALLBACK) for target in FULL_FALLBACKS]
        write_probe(
            f"pointer-probe-{when}",
            f"points-{when}",
            f'Eval-only skill that points to four skills with "FOLLOW `/X` if available" in a step that comes '
            f"{when.replace('-', ' ')}, so the evals can check whether a pointer still loads late in the work. Never shipped.",
            rules,
            quote_fallback=False,
            opening=opening,
        )


if __name__ == "__main__":
    main()
