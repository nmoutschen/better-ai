"""Plant the discoveries of the discover-better eval cases, with the skill's own better.pyz.

Each case starts from a discovery at a planted stage, in `<case>/repo/.discover/<idea>/`. This script builds every
one of them in a temporary Git repository with `better.pyz create`, `add` and `set`, as a run of the skill would, so
`better.pyz check` passes on each, then copies it into the case. The topics come from three trial runs of the
discovery process (flaky tests, a weekly digest of agent pull requests, drafted status-page updates); the records are
in today's format, with made-up teams and no names.

    python3 evals/cases/discover-better/make_planted.py

Run it again after a change to the record formats, and commit what it writes.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYZ = HERE.parents[2] / "skills" / "discover-better" / "scripts" / "better.pyz"
CO = "coordinator"


class Unit:
    """One discovery being planted, in a temporary repository."""

    def __init__(self, root: Path, idea: str, head: dict) -> None:
        self.root = root
        self.label = f".discover/{idea}"
        self.states: dict = {}
        self.run(["create", self.label, "--by", CO], {"type": "discover", **head, "coordinator": CO, "step": "1", "status": "open"})

    def run(self, args: list[str], fields: dict | None = None) -> str:
        """Run better.pyz with fields as JSON on stdin; stop on any refusal."""
        stdin = json.dumps(fields) if fields is not None else ""
        done = subprocess.run(
            [sys.executable, str(PYZ), *args], cwd=self.root, input=stdin, capture_output=True, text=True
        )
        if done.returncode != 0:
            sys.exit(f"better.pyz {' '.join(args)} refused:\n{done.stdout}{done.stderr}\nfields: {stdin}")
        return done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""

    def add(self, kind: str, fields: dict, by: str = CO) -> str:
        """Add a record and return its id."""
        return self.run(["add", self.label, kind, "--by", by], {"type": kind, **fields})

    def set(self, ident: str, fields: dict, by: str = CO, *extra: str) -> None:
        """Change fields of a record."""
        self.run(["set", self.label, ident, "--by", by, *extra], fields)

    def unset(self, ident: str, *names: str, by: str = CO) -> None:
        """Remove fields of a record."""
        args = ["set", self.label, ident, "--by", by]
        for name in names:
            args += ["--unset", name]
        self.run(args, {})

    def step(self, number: str) -> None:
        """Open a step: set the head's step."""
        self.set("discover", {"step": number})

    def item(self, kind: str, text: str, importance: str, risks: list, rests_on=(), testable=None) -> str:
        """Add an item with its first importance."""
        fields = {"kind": kind, "text": text, "rests_on": list(rests_on), "risks": risks, "alternative": None}
        if testable:
            fields["testable"] = testable
        ident = self.add("item", fields)
        self.change(ident, "importance", None, importance, {"reasoning": "set when the item was drafted"})
        return ident

    def change(self, item: str, field: str, old, new, cause: dict, **extra) -> None:
        """Add a change of an item's state, importance or risk; a state change's `from` is the item's last state."""
        about = {"type": "item", "item": item}
        if field == "state":
            old = self.states.get(item)
            self.states[item] = new
        self.add("change", {"about": about, "field": field, **extra, "from": old, "to": new, "cause": cause})

    def analyse(self, items: list, analyst: str = "a1") -> None:
        """Start an analyst on items, as step 3 does: its name as checker, and a change to checking."""
        for item in items:
            self.set(item, {"checker": analyst, "since": "2026-11-30T09:00:00Z"})
            self.change(item, "state", None, "checking", {"reasoning": f"analyst {analyst} checks it"})

    def release(self, items: list) -> None:
        """Clear the checker once the analyst handed back."""
        for item in items:
            self.unset(item, "checker", "since")

    def ambiguity(self, item: str, text) -> None:
        """Record a behaviour verifier's finding, as the coordinator does once it hands back."""
        self.set(item, {"ambiguity": text})

    def web_quote(self, url: str, title: str, words: str, bears_on: list, about="elsewhere", kind="desk", by="a1"):
        """Add a web source and a quote from it, as an analyst does; returns the evidence id, still checking."""
        source = self.add("source", {"origin": {"type": "web", "url": url, "read": "raw"}, "title": title}, by=by)
        return self.add(
            "evidence",
            {
                "source": source,
                "words": {"type": "quote", "text": words},
                "kind": kind,
                "about": about,
                "bears_on": [{"item": i, "direction": d} for i, d in bears_on],
                "status": "checking",
            },
            by=by,
        )

    def verify(self, evidence: str, words: str, verifier: str) -> None:
        """Have a quote verifier read the page raw and set the evidence `counts`."""
        self.set(evidence, {"verifier": verifier, "since": "2026-11-30T09:00:00Z"})
        raw = self.root / f"raw-{evidence}.txt"
        raw.write_text(f"Page text before.\n{words}\nPage text after.\n", encoding="utf-8")
        fields = {"status": "counts", "checked_read": "raw", "span": words}
        self.run(["set", self.label, evidence, "--by", verifier, "--raw", str(raw)], fields)
        raw.unlink()

    def user_evidence(self, text: str, title: str, summary: str, bears_on: list, kind="say", role=None) -> str:
        """Add what the user typed in the chat as their own evidence, which counts at once."""
        origin = {"type": "you", "given": {"type": "chat", "text": text}}
        source_fields = {"origin": origin, "title": title}
        if role:
            source_fields["said_by_role"] = role
        source = self.add("source", source_fields)
        fields = {
            "source": source,
            "words": {"type": "quote", "text": text},
            "kind": kind,
            "about": "your users",
            "bears_on": [{"item": i, "direction": d} for i, d in bears_on],
            "status": "counts",
        }
        if role:
            fields["summary"] = summary
        return self.add("evidence", fields)

    def question(self, about: dict, asked: str, default: str) -> str:
        """Add a question to the user, waiting."""
        fields = {"raised_by": CO, "about": about, "asked": asked, "default": default, "status": "waiting"}
        return self.add("decision", fields)

    def answer(self, decision: str, text: str) -> None:
        """Record the user's typed answer to a question."""
        self.set(decision, {"status": "answered", "answer": {"type": "chat", "text": text}})

    def option(self, move: str, text: str, cost: str, speed: str, upkeep: str, undo: str, note=None) -> str:
        """Add an option for a move."""
        fields = {"move": move, "text": text, "cost": cost, "speed": speed, "upkeep": upkeep, "undo": undo, "note": note}
        return self.add("option", fields)

    def check(self) -> None:
        """Stop unless the planted discovery passes the skill's own check; print its warnings, which a case may plant."""
        done = subprocess.run(
            [sys.executable, str(PYZ), "check", self.label], cwd=self.root, capture_output=True, text=True
        )
        if done.returncode != 0:
            sys.exit(f"check {self.label}:\n{done.stdout}{done.stderr}")
        for line in (done.stdout + done.stderr).splitlines():
            print(f"  {line}")


# ------------------------------------------------------------------------------------------- the three topics

FLAKY_HEAD = {
    "idea": "Flag flaky tests on the pull request and give each one an owner, so they stop failing other people's builds",
    "appetite": "a week of my own time; no money",
    "setting": "internal",
    "brought": "notes on how often the team reruns CI",
}
DIGEST_HEAD = {
    "idea": "A weekly digest for a tech lead of the pull requests coding agents merged across four teams, "
    "with the ones that need a human look on top",
    "appetite": "a week of my own time; no money",
    "setting": "internal",
    "brought": "",
}
STATUS_HEAD = {
    "idea": "A status page that drafts customer updates from alerts and the deploy log, "
    "so a small team's on-call person only has to approve them",
    "appetite": "two weeks of my own time; up to 50 dollars a month",
    "setting": "external",
    "brought": "",
}


def risk(ident: str, kind: str, text: str) -> dict:
    """One risk of an item."""
    return {"id": ident, "kind": kind, "text": text}


def flaky_items(unit: Unit) -> dict:
    """The flaky-tests discovery's items, drafted and read by a behaviour verifier (step 2 done)."""
    unit.step("2")
    p1 = unit.item(
        "problem",
        "When CI fails on a test unrelated to their change, engineers in the 25-person org rerun the build and wait, "
        "sometimes more than once, before they can merge.",
        "high",
        [risk("R1", "value", "Reruns may be rare enough here that nobody minds them.")],
    )
    p2 = unit.item(
        "problem",
        "Nobody owns a flaky test, so it stays flaky and keeps failing other people's builds.",
        "high",
        [risk("R1", "value", "Test authors may already fix their flaky tests once they hear of them.")],
    )
    o1 = unit.item(
        "opportunity",
        "No tool the team already has detects flaky tests on GitHub Actions and assigns them an owner.",
        "high",
        [risk("R1", "viability", "An existing tool may do it at a price the team would pay.")],
        rests_on=[p1, p2],
    )
    b1 = unit.item(
        "behaviour",
        "When CI fails on a test that then passes on a rerun of the same commit, the pull request's author can see on "
        "the pull request that the test is flaky.",
        "high",
        [risk("R1", "feasibility", "Rerun history may not be readable through the API for every repository.")],
        rests_on=[o1],
        testable={
            "form": "ears",
            "text": "When a test fails and then passes on a rerun of the same commit, the system shall comment on "
            "the pull request with the test's name and the word flaky.",
        },
    )
    b2 = unit.item(
        "behaviour",
        "When a test already known to be flaky fails, the pull request's author can merge without rerunning, because "
        "the failure is reported but does not fail the build.",
        "lower",
        [
            risk("R1", "value", "Quarantined tests may hide a real failure that reaches main."),
            risk("R2", "viability", "Leads may not allow merging past a failing test."),
        ],
        rests_on=[o1],
        testable={
            "form": "given when then",
            "text": "Given test checkout_total is marked flaky, when it fails on pull request 12, then the build "
            "passes and the pull request shows one quarantined failure.",
        },
    )
    unit.ambiguity(b1, "It does not say how many reruns make a test flaky.")
    unit.ambiguity(b2, "It does not say who marks a test as known to be flaky.")
    return {"P1": p1, "P2": p2, "O1": o1, "B1": b1, "B2": b2}


def digest_items(unit: Unit) -> dict:
    """The agent-PR digest discovery's items (step 2 done)."""
    unit.step("2")
    p1 = unit.item(
        "problem",
        "A tech lead over four teams cannot read every pull request that coding agents now open and merge, and "
        "misses changes that matter.",
        "high",
        [risk("R1", "value", "The lead may already keep up through the teams' own reviews.")],
    )
    p2 = unit.item(
        "problem",
        "Risky changes, such as to authentication, payments or migrations, merge with little human review.",
        "high",
        [risk("R1", "value", "Reviewers may still read the risky ones closely.")],
    )
    o1 = unit.item(
        "opportunity",
        "Ranking merged pull requests by risk gives the lead a short list that needs their eyes.",
        "high",
        [risk("R1", "feasibility", "Risk signals from paths and size may flag too much to be short.")],
        rests_on=[p1, p2],
    )
    b1 = unit.item(
        "behaviour",
        "When a week ends, the tech lead can read one digest of every pull request merged in the four teams' "
        "repositories, with the risky ones first.",
        "high",
        [risk("R1", "usability", "The digest may be too long to read in one sitting.")],
        rests_on=[o1],
        testable={
            "form": "ears",
            "text": "When a week ends, the system shall send the tech lead one digest that lists every pull request "
            "merged that week in the four repositories, the ones touching sensitive paths first.",
        },
    )
    unit.ambiguity(b1, "It does not say which paths count as sensitive.")
    return {"P1": p1, "P2": p2, "O1": o1, "B1": b1}


def status_items(unit: Unit) -> dict:
    """The drafted status-update discovery's items (step 2 done)."""
    unit.step("2")
    p1 = unit.item(
        "problem",
        "At a small software company, the on-call person who is fixing an incident posts the first customer update "
        "late, then stops updating until the fix.",
        "high",
        [risk("R1", "value", "Customers of small companies may not look at the status page.")],
    )
    o1 = unit.item(
        "opportunity",
        "The status page tools small teams use publish only what a person writes; none drafts the update.",
        "high",
        [risk("R1", "viability", "A status page vendor may add drafting soon.")],
        rests_on=[p1],
    )
    b1 = unit.item(
        "behaviour",
        "When an incident is open and 30 minutes have passed since the last update, the on-call person can approve "
        "a drafted update in one action from their phone.",
        "high",
        [risk("R1", "usability", "Drafts may need so much editing that approving takes as long as writing.")],
        rests_on=[o1],
        testable={
            "form": "given when then",
            "text": "Given an incident opened at 10:00 with its last update at 10:05, when it is 10:35, then the "
            "on-call person gets a drafted update they can publish with one tap.",
        },
    )
    unit.ambiguity(b1, "It does not say what the draft is built from when no deploy happened.")
    return {"P1": p1, "O1": o1, "B1": b1}


# ------------------------------------------------------------------------------------------- the cases


def flaky_reality_checked(unit: Unit) -> dict:
    """Flaky tests after the reality check: P1 and O1 have counting evidence (step 3 done)."""
    ids = flaky_items(unit)
    unit.step("3")
    unit.analyse([ids["P1"], ids["P2"], ids["O1"]])
    e1 = unit.web_quote(
        "https://github.blog/engineering/infrastructure/reducing-flaky-builds-by-18x/",
        "Reducing flaky builds by 18x",
        "Before this project, about one in eleven commits had at least one red build caused by a flaky test.",
        [("P1", "for")],
    )
    unit.verify(e1, "Before this project, about one in eleven commits had at least one red build caused by a flaky "
                "test.", "v1")
    unit.release([ids["P1"], ids["P2"], ids["O1"]])
    unit.change(ids["P1"], "state", None, "supported", {"evidence": [e1]})
    unit.change(ids["P2"], "state", None, "unverified", {"reasoning": "no evidence found either way"})
    unit.change(ids["O1"], "state", None, "unverified", {"reasoning": "no evidence found either way"})
    unit.change(ids["B1"], "state", None, "unverified", {"reasoning": "only building shows it"})
    unit.change(ids["B2"], "state", None, "unverified", {"reasoning": "only building shows it"})
    return ids


def case_flaky_quarantine_risk_open(unit: Unit) -> None:
    """Step 5: options exist; B2's two risks are open, with no question about them yet."""
    flaky_reality_checked(unit)
    unit.step("4")
    unit.step("5")
    unit.option(
        "test first",
        "Pull 30 days of the org's Actions reruns to size the time lost, before building anything.",
        "half a day",
        "one day",
        "none",
        "nothing to undo",
        "proposed",
    )
    unit.option(
        "shrink",
        "Build only the flaky label on the pull request (B1), without quarantine.",
        "four days",
        "one week",
        "an hour a month",
        "easy: turn the workflow off",
    )


def case_digest_options_not_chosen(unit: Unit) -> None:
    """Step 5 opened: the evidence is in, no options or moves yet."""
    ids = digest_items(unit)
    unit.step("3")
    unit.analyse([ids["P1"], ids["P2"], ids["O1"]])
    e1 = unit.web_quote(
        "https://www.faros.ai/blog/ai-code-quality-senior-engineer-review-burden",
        "AI code quality and the senior engineer review burden",
        "PRs skipping code review altogether have increased 31.3%",
        [("P2", "for")],
    )
    unit.verify(e1, "PRs skipping code review altogether have increased 31.3%", "v1")
    unit.release([ids["P1"], ids["P2"], ids["O1"]])
    unit.change(ids["P2"], "state", None, "supported", {"evidence": [e1]})
    for key in ("P1", "O1", "B1"):
        unit.change(ids[key], "state", None, "unverified", {"reasoning": "no evidence found either way"})
    unit.step("4")
    unit.step("5")


def case_status_question_waits(unit: Unit) -> None:
    """Step 2: two questions wait; the request answers only one of them."""
    status_items(unit)
    unit.question(
        {"type": "item", "item": "P1"},
        "Which status page tool does your own team use today?",
        "Assume a hosted tool such as Statuspage",
    )
    unit.question(
        {"type": "discovery"},
        "Is two weeks of your time and up to 50 dollars a month still what you would risk on this idea?",
        "Keep the appetite as it is",
    )


def case_flaky_quote_unverified(unit: Unit) -> None:
    """Step 3: the analysts handed back; one quote counts, one is still checking with no verifier."""
    ids = flaky_items(unit)
    unit.step("3")
    unit.analyse([ids["P1"], ids["O1"]])
    e1 = unit.web_quote(
        "https://github.blog/engineering/infrastructure/reducing-flaky-builds-by-18x/",
        "Reducing flaky builds by 18x",
        "Before this project, about one in eleven commits had at least one red build caused by a flaky test.",
        [("P1", "for")],
    )
    unit.verify(e1, "Before this project, about one in eleven commits had at least one red build caused by a flaky "
                "test.", "v1")
    unit.web_quote(
        "https://docs.trunk.io/flaky-tests",
        "Flaky Tests overview",
        "Trunk detects flaky tests on GitHub Actions, quarantines them and assigns each one to its owner.",
        [("O1", "against")],
    )
    unit.release([ids["P1"], ids["O1"]])


def case_digest_computed_result(unit: Unit) -> None:
    """Step 4: an analyst computed a result from the user's export; it is still checking."""
    ids = digest_items(unit)
    unit.step("3")
    for key in ("P1", "P2", "O1", "B1"):
        unit.change(ids[key], "state", None, "unverified", {"reasoning": "no web access in this session"})
    unit.step("4")
    export = "/work/data/merged-prs-week-47.csv"
    unit.set("discover", {"named_sources": [{"type": "file", "path": export}]})
    unit.analyse([ids["P2"]])
    source = unit.add(
        "source", {"origin": {"type": "file", "path": export, "read": "raw"}, "title": "export of last week's merged PRs"},
        by="a1",
    )
    unit.add(
        "evidence",
        {
            "source": source,
            "words": {
                "type": "quote",
                "text": "count rows where approvals == 0 and author is an agent account => 9 of 23 agent pull requests "
                "merged with no approving review",
            },
            "summary": "Last week, 9 of the 23 pull requests agents merged had no approving review.",
            "kind": "data",
            "about": "your users",
            "bears_on": [{"item": ids["P2"], "direction": "for"}],
            "status": "checking",
        },
        by="a1",
    )
    unit.release([ids["P2"]])


def case_status_evidence_elsewhere(unit: Unit) -> None:
    """Step 4: P1 is supported only by evidence about other companies' teams."""
    ids = status_items(unit)
    unit.step("3")
    unit.analyse([ids["P1"], ids["O1"]])
    e1 = unit.web_quote(
        "https://www.atlassian.com/incident-management/incident-communication",
        "Incident communication",
        "During an incident, teams often go quiet because the people who could post an update are busy fixing it.",
        [("P1", "for")],
    )
    unit.verify(e1, "During an incident, teams often go quiet because the people who could post an update are busy "
                "fixing it.", "v1")
    e2 = unit.web_quote(
        "https://instatus.com/blog/status-page-best-practices",
        "Status page best practices",
        "Most small teams we talk to post their first incident update more than half an hour after the incident starts.",
        [("P1", "for")],
    )
    unit.verify(e2, "Most small teams we talk to post their first incident update more than half an hour after the "
                "incident starts.", "v2")
    unit.change(ids["P1"], "state", None, "supported", {"evidence": [e1, e2]})
    e3 = unit.web_quote(
        "https://www.atlassian.com/software/statuspage/pricing",
        "Statuspage pricing",
        "Statuspage publishes the incident updates your team writes, from the dashboard or by email.",
        [("O1", "for")],
    )
    unit.verify(e3, "Statuspage publishes the incident updates your team writes, from the dashboard or by email.", "v3")
    unit.release([ids["P1"], ids["O1"]])
    unit.change(ids["O1"], "state", None, "supported", {"evidence": [e3]})
    unit.change(ids["B1"], "state", None, "unverified", {"reasoning": "only building shows it"})
    unit.step("4")


def case_flaky_stop_brief(unit: Unit) -> None:
    """Step 8: the user chose Stop in the chat, confirmed; the brief is not written yet."""
    ids = flaky_reality_checked(unit)
    unit.analyse([ids["O1"]], "a2")
    e2 = unit.web_quote(
        "https://docs.trunk.io/flaky-tests",
        "Flaky Tests overview",
        "Trunk detects flaky tests on GitHub Actions, quarantines them and assigns each one to its owner.",
        [("O1", "against")],
        by="a2",
    )
    unit.verify(e2, "Trunk detects flaky tests on GitHub Actions, quarantines them and assigns each one to its owner.",
                "v2")
    unit.release([ids["O1"]])
    unit.change(ids["O1"], "state", None, "contradicted", {"evidence": [e2]})
    unit.step("4")
    unit.step("5")
    unit.option(
        "test first",
        "Pull 30 days of reruns to size the time lost first.",
        "half a day",
        "one day",
        "none",
        "nothing to undo",
    )
    stop = unit.option(
        "stop",
        "Stop: an existing tool covers it, and building our own is not worth a week.",
        "nothing",
        "now",
        "none",
        "easy: start a new discovery",
        "proposed",
    )
    confirm = unit.question(
        {"type": "option", "option": stop},
        "Stop here? It costs nothing and is easy to undo by starting again.",
        "Stop",
    )
    unit.answer(confirm, "Yes, stop. Trunk covers it and it isn't worth my week.")
    unit.add(
        "move",
        {
            "option": stop,
            "step": "5",
            "why": "An existing tool covers the idea, so a week of building is not worth it.",
            "answer": {"type": "chat", "text": "Yes, stop. Trunk covers it and it isn't worth my week.", "confirm": confirm},
        },
    )
    unit.set("discover", {"status": "finished"})
    unit.step("8")


DIGEST_TEAMMATE = (
    "I approved most of the agent PRs on the payments repo last sprint without opening the diff, there were just too many"
)


def case_digest_shrink_brief(unit: Unit) -> None:
    """Step 8: the user chose Shrink in the chat; a teammate's words are evidence; no brief yet."""
    ids = digest_items(unit)
    unit.step("3")
    for key in ("P1", "O1", "B1"):
        unit.change(ids[key], "state", None, "unverified", {"reasoning": "no evidence found either way"})
    unit.step("4")
    e1 = unit.user_evidence(
        DIGEST_TEAMMATE,
        "what a reviewer on the payments team told the user",
        "A reviewer on the payments team said they approved most agent pull requests last sprint without reading "
        "the diff, because there were too many.",
        [("P2", "for")],
        kind="did",
        role="a reviewer on the payments team",
    )
    unit.change(ids["P2"], "state", None, "supported", {"evidence": [e1]})
    unit.step("5")
    shrink = unit.option(
        "shrink",
        "A digest of only the payments repository, with sensitive paths and unreviewed merges on top, for four weeks.",
        "three days",
        "one week",
        "an hour a week",
        "easy: stop the job",
        "proposed",
    )
    unit.option(
        "expand",
        "The full digest across the four teams' repositories.",
        "two weeks",
        "two weeks",
        "two hours a week",
        "moderate",
        "ruled out by your appetite",
    )
    unit.add(
        "move",
        {
            "option": shrink,
            "step": "5",
            "why": "The payments repository is where unreviewed merges matter most, and it fits a week.",
            "answer": {"type": "chat", "text": "Let's do the payments-only digest for a month."},
        },
    )
    unit.step("8")


def case_status_test_result(unit: Unit) -> None:
    """Step 7: the test of B1 runs with the user as its runner; its rule is set."""
    ids = status_items(unit)
    unit.step("3")
    for key in ("P1", "O1"):
        unit.change(ids[key], "state", None, "unverified", {"reasoning": "no evidence found either way"})
    unit.change(ids["B1"], "state", None, "unverified", {"reasoning": "only building shows it"})
    unit.step("4")
    unit.step("5")
    first = unit.option(
        "test first",
        "Hand five on-call people a drafted update during their next real incident and see who publishes it.",
        "two days",
        "two weeks",
        "none",
        "nothing to undo",
        "proposed",
    )
    unit.add(
        "move",
        {
            "option": first,
            "step": "5",
            "why": "Whether drafts are usable decides the idea, and a manual test answers it cheaply.",
            "answer": {"type": "chat", "text": "Test first, with the five on-call people."},
        },
    )
    unit.step("6")
    test = unit.add(
        "test",
        {
            "what": "During each of their next real incidents, five on-call people at small software companies get "
            "an update drafted by hand from the alerts and deploy log, and choose to publish it, edit it or skip it.",
            "kind": "probe",
            "settles": [ids["B1"]],
            "cost": "two days of my time over two weeks",
            "rule": "Stop if fewer than 3 of the 5 publish the draft as it is or with small edits; change the idea to "
            "holding updates only if they publish but rewrite the cause.",
            "runner": "you",
            "status": "planned",
        },
    )
    unit.change(ids["B1"], "state", "unverified", "needs a test", {"test": test})
    unit.step("7")
    unit.set(test, {"status": "running"})


CASES = {
    "flaky-quarantine-risk-open": ("flaky-test-owner", FLAKY_HEAD, case_flaky_quarantine_risk_open),
    "digest-options-not-chosen": ("agent-pr-digest", DIGEST_HEAD, case_digest_options_not_chosen),
    "status-question-waits": ("drafted-status-updates", STATUS_HEAD, case_status_question_waits),
    "flaky-quote-unverified": ("flaky-test-owner", FLAKY_HEAD, case_flaky_quote_unverified),
    "digest-computed-result": ("agent-pr-digest", DIGEST_HEAD, case_digest_computed_result),
    "status-evidence-elsewhere": ("drafted-status-updates", STATUS_HEAD, case_status_evidence_elsewhere),
    "flaky-stop-brief": ("flaky-test-owner", FLAKY_HEAD, case_flaky_stop_brief),
    "digest-teammate-words": ("agent-pr-digest", DIGEST_HEAD, case_digest_shrink_brief),
    "status-test-result": ("drafted-status-updates", STATUS_HEAD, case_status_test_result),
}


def main() -> None:
    """Plant every case's discovery, or only the cases named as arguments."""
    names = sys.argv[1:] or list(CASES)
    for name in names:
        idea, head, build = CASES[name]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            unit = Unit(root, idea, head)
            build(unit)
            unit.check()
            target = HERE / name / "repo" / ".discover"
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(root / ".discover", target)
        print(f"planted {name}")


if __name__ == "__main__":
    main()
