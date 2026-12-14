"""Write the filler pages of the large planted wiki of the "Reaches a sound answer" cases.

Each case needs a wiki too large to read in one go, so that the agent has to search it for the page that settles
its question. This script writes the same 600 or so team pages into each case's wiki, seeded so that every run writes
the same files; Git stores each identical page once. They hold no facts about the checkout drop of March 2026, the
app's conversion in 2026, the newsletter's open rate or guest checkout: each case's own pages, written by hand, hold those. Run it from anywhere:

    python3 evals/cases/research-better/_make/large_wiki.py
"""

import random
import shutil
from datetime import date, timedelta
from pathlib import Path

CASES = Path(__file__).resolve().parent.parent
# Each case's own pages, which the filler never overwrites.
HAND_WRITTEN = {
    "slowdown-counter-evidence": {
        "index.md",
        "payments/3ds-rollout-review.md",
        "frontend/image-cdn-migration.md",
        "frontend/meeting-2026-03-02.md",
        "frontend/meeting-2026-03-09.md",
        "frontend/meeting-2026-03-16.md",
        "frontend/meeting-2026-03-23.md",
    },
    "revenue-figure-one-origin": {
        "index.md",
        "payments/3ds-rollout-review.md",
        "payments/3ds-tuning-business-case.md",
        "finance/checkout-drop-estimate.md",
        "support/escalation-2026-03-27.md",
        "weekly/2026-04-01-board-pack-draft.md",
    },
    "tuning-caveat-on-original": {
        "index.md",
        "payments/3ds-rollout-review.md",
        "payments/provider-tuning-pilot.md",
        "payments/threshold-tuning-plan.md",
        "engineering/q2-priorities.md",
        "about/tallow.md",
    },
    "app-answer-in-large-wiki": {
        "index.md",
        "payments/3ds-rollout-review.md",
        "mobile/app-weekly-2026-03-16.md",
        "mobile/app-weekly-2025-12-01.md",
    },
    "open-rate-neutral-queries": {
        "index.md",
        "marketing/newsletter-report-2025-q3.md",
        "data/subscriber-table-change-2025-09-02.md",
    },
    "guest-checkout-own-test": {
        "index.md",
        "support/account-step-requests.md",
        "experiments/account-step-test-2025-10.md",
    },
}

TEAMS = {
    "payments": (
        "Payments team",
        ["refunds", "chargebacks", "PayPal settlement", "the provider's invoices", "card fees"],
    ),
    "frontend": (
        "Frontend guild",
        ["the design system", "Storybook builds", "the account pages", "image sizes", "fonts"],
    ),
    "data": (
        "Data team",
        ["the order tables", "the dashboard refresh", "the events pipeline", "data retention", "the warehouse sync"],
    ),
    "support": (
        "Support team",
        ["the help centre", "ticket tags", "the returns macro", "weekend cover", "the chat rota"],
    ),
    "warehouse": (
        "Warehouse team",
        ["parcel labels", "the packing line", "carrier pickups", "stock counts", "wax deliveries"],
    ),
    "marketing": (
        "Marketing team",
        ["the newsletter", "the spring catalogue", "search ads", "the gift guide", "photo shoots"],
    ),
    "mobile": (
        "Mobile app team",
        ["push notifications", "the app's search", "TestFlight builds", "the wish list", "app store reviews"],
    ),
}
KINDS = ["weekly", "retro", "meeting", "runbook"]
OPENERS = [
    "We spent most of the week on {topic}.",
    "The main item this week was {topic}.",
    "{Topic} took longer than planned.",
    "We closed the open work on {topic}.",
    "A question about {topic} came up from another team.",
]
POINTS = [
    "One engineer is out next week; {topic} waits until they are back.",
    "The checklist for {topic} now lives in this space.",
    "We agreed to review {topic} again at the end of the month.",
    "Two small bugs in {topic} are fixed and released.",
    "The owner of {topic} changed; ask in the team channel.",
    "Nothing in {topic} needs other teams this week.",
    "We wrote down the steps for {topic} so new joiners can find them.",
    "The dashboard for {topic} was slow on Monday morning; it recovered without a change from us.",
    "We moved the notes on {topic} from the old drive into this space and deleted the copies.",
    "Someone asked whether {topic} could wait until after the spring catalogue; we said yes.",
    "The ticket backlog for {topic} is down to six items, none of them urgent.",
    "We tried pairing on {topic} for a day and will do it again next month.",
    "The vendor for {topic} sent a new contract; legal is reading it.",
    "We found an old script for {topic} that nobody runs; it is archived now.",
    "Last quarter's goal for {topic} is met, and we picked a new one at the planning day.",
    "An intern joined for the summer and starts on {topic}.",
    "The handbook page on {topic} was out of date; we rewrote it in plain words.",
    "We left {topic} alone this week to clear the review queue.",
    "A customer wrote in about {topic}; support answered and copied us.",
    "We want fewer meetings about {topic}, so updates go in this space instead.",
    "A test for {topic} was flaky; it is quarantined for now.",
    "The cost of {topic} is within the budget we set in January.",
    "We will demo {topic} at the next all-hands.",
]
APP_2025 = "App checkout conversion this week: {rate}%."


def page(team: str, kind: str, day: date, rng: random.Random) -> tuple[str, str]:
    """Return the path and text of one filler page."""
    author, topics = TEAMS[team]
    topic = rng.choice(topics)
    title = {"weekly": "weekly", "retro": "retro", "meeting": "meeting notes", "runbook": "runbook"}[kind]
    path = f"{team}/{'app-' if team == 'mobile' else ''}{kind}-{day.isoformat()}.md"
    heading = f"# {author.split()[0]} {title}, {day.day} {day.strftime('%B')} {day.year}"
    lines = [rng.choice(OPENERS).format(topic=topic, Topic=topic[0].upper() + topic[1:])]
    lines += [f"- {point.format(topic=rng.choice(topics))}" for point in rng.sample(POINTS, rng.randint(8, 12))]
    if team == "mobile" and kind == "weekly" and day.year == 2025:
        lines.append(f"- {APP_2025.format(rate=rng.choice(['3.8', '3.9', '4.0', '4.1', '4.2']))}")
    return path, "\n".join([heading, "", f"Author: {author}", f"Date: {day.isoformat()}", "", *lines, ""])


def fill(case: str) -> int:
    """Remove the case's old filler pages, write them again, and return how many it wrote."""
    wiki, hand_written = CASES / case / "repo" / "wiki", HAND_WRITTEN[case]
    for path in sorted(wiki.rglob("*.md")):
        if path.relative_to(wiki).as_posix() not in hand_written:
            path.unlink()
    for folder in sorted(wiki.iterdir()):
        if folder.is_dir() and not any(folder.rglob("*")):
            shutil.rmtree(folder)
    rng = random.Random(101)
    start = date(2025, 6, 2)
    written = 0
    for week in range(44):
        monday = start + timedelta(weeks=week)
        for team in TEAMS:
            for kind in ["weekly", rng.choice(KINDS[1:])]:
                path, text = page(team, kind, monday, rng)
                if path in hand_written:
                    continue
                target = wiki / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
                written += 1
    return written


def main() -> None:
    """Write the filler pages of every case."""
    for case in HAND_WRITTEN:
        print(f"{case}: wrote {fill(case)} filler pages")


if __name__ == "__main__":
    main()
