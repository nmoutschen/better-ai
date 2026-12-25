"""What research-better adds to the record verbs."""

from __future__ import annotations

from .. import paths, quotes, records


@records.set_step("research-better")
def stamp_changes(ctx: records.SetContext) -> None:
    """The brief's `changes`: the patch holds the new entries first, then every earlier entry exactly as the brief holds it.
    The command stamps the new entries, so no agent types a time, and nothing earlier is dropped or rewritten. A patch
    that is not a list, or whose entries are not objects, is left to the schema."""
    changes = ctx.patch.get("changes")
    earlier = ctx.record.get("changes")
    if not isinstance(earlier, list):  # a brief written before `changes` existed: every entry of the patch is new
        earlier = []
    if not isinstance(changes, list):
        return
    fresh = len(changes) - len(earlier)
    if fresh < 0 or changes[fresh:] != earlier:
        raise paths.refusal(
            ctx.unit.label,
            "changes must hold the new entries first, then every earlier entry as the brief shows it",
            "Give the earlier entries back unchanged after the new ones",
        )
    ctx.patch["changes"] = _stamped(ctx, changes[:fresh]) + earlier


def _stamped(ctx: records.SetContext | records.CreateContext, new: list) -> list:
    """New entries of `changes` with their time. One that holds `at` is refused: no agent types a time."""
    if any(isinstance(entry, dict) and "at" in entry for entry in new):
        raise paths.refusal(ctx.unit.label, "a new entry in changes holds `at`", "remove 'at' from the new entries")
    stamped = ctx.run.now().strftime(records.TIME)
    return [{"at": stamped, **e} if isinstance(e, dict) else e for e in new]


@records.set_step("research-better")
def old_decision_needs_the_new_fields(ctx: records.SetContext) -> None:
    """A decision written before this change has no `raised_by` or `about`: `set` on it must give them."""
    record = ctx.record
    if record.get("type") != "decision" or ("raised_by" in record and "about" in record):
        return
    missing = [name for name in ("raised_by", "about") if name not in record and name not in ctx.patch]
    if missing:
        raise paths.refusal(
            ctx.unit.label,
            f"{record.get('id')} was written before this change and has no {' or '.join(missing)}",
            "give "
            + " and ".join(missing)
            + ' in the same set, such as {"raised_by": "coordinator", "about": {"type": "board"}}',
        )


@records.create_step("research-better")
def stamp_first_changes(ctx: records.CreateContext) -> None:
    """The `changes` a new board starts with are stamped as `set` stamps new ones. A value that is not a list is left to
    the schema."""
    changes = ctx.record.get("changes")
    if isinstance(changes, list):
        ctx.record["changes"] = _stamped(ctx, changes)


RAW_THEN = "save the text of the page you read to a file outside the board and run again with --raw <file>"


@records.add_guard("research-better", "claim")
def claim_starts_unchecked(ctx: records.AddContext) -> None:
    """A claim is added `unchecked`: only `set` by a verifier, with the page it read, makes it `verified`."""
    if ctx.record.get("status") != "unchecked":
        raise paths.refusal(
            ctx.unit.label, 'a new claim must have "status": "unchecked"', "add it unchecked: a verifier checks it"
        )


@records.add_guard("research-better", "claim")
def quote_is_on_the_page(ctx: records.AddContext) -> None:
    """With `--raw`, the text of the page the worker read, a claim whose quote does not occur in it is refused, so the
    worker corrects it and no verifier has to. A quote that is not text is left to the schema."""
    quote = ctx.record.get("quote")
    ctx.raw_read = True
    if ctx.raw is not None and isinstance(quote, str):
        quotes.check_quoted(ctx, quote, RAW_THEN)


@records.set_step("research-better")
def owner_is_not_replaced(ctx: records.SetContext) -> None:
    """Only the owner of a question and the coordinator change or remove its `owner`."""
    owner = ctx.record.get("owner")
    if ctx.record.get("type") != "question" or not isinstance(owner, str):
        return
    if "owner" not in ctx.unsets and ctx.patch.get("owner", owner) == owner:
        return
    if ctx.by not in (owner, records.written_by(ctx.unit, "coordinator")):
        raise paths.refusal(
            ctx.unit.label,
            f"{ctx.record.get('id')} is owned by {owner}, and only {owner} or the coordinator changes its owner",
            "Take another question, or name yourself with --by if it is yours",
        )


@records.set_step("research-better")
def verified_needs_the_page_read(ctx: records.SetContext) -> None:
    """A claim set `verified`, or a verified claim whose span, quote or source changes, needs `--raw`: the text of the page the
    verifier read. Each passage of the span (joined by " ... ") must occur in it, and the quote in the span; the
    command keeps the file's `sha256`. A claim that stops being verified loses its `sha256`. A verified claim whose
    `claim` or `question` changes is refused unless the same `set` takes it out of `verified`: the verdict was on the old
    wording."""
    record, patch = ctx.record, ctx.patch
    if record.get("type") != "claim":
        return
    status = patch.get("status", record.get("status"))
    if "sha256" in patch or ("sha256" in ctx.unsets and status == "verified"):
        raise paths.refusal(ctx.unit.label, "sha256 is computed by better.pyz from --raw", "leave sha256 out")
    if status != "verified":
        if "sha256" in record and "sha256" not in ctx.unsets:
            ctx.unsets = (*ctx.unsets, "sha256")
        return
    judged = [k for k in ("claim", "question") if k in patch and patch[k] != record.get(k)]
    if record.get("status") == "verified" and judged:
        # The verifier judged this wording against this question: new ones need a new verdict, not a new page.
        raise paths.refusal(
            ctx.unit.label,
            f"{record.get('id')} is verified, and its {' and '.join(judged)} changes what the verifier judged",
            'set "status": "unchecked" in the same set, with --unset checker, span, hard and any differs, '
            "so a verifier checks the new wording",
        )
    rechecked = ("span", "quote", "source")  # a claim that keeps its page and passage keeps its check
    if record.get("status") == "verified" and ctx.raw is None and not any(k in patch for k in rechecked):
        return
    span = patch.get("span", record.get("span"))
    if not isinstance(span, str) or not span.strip():
        raise paths.refusal(ctx.unit.label, "verified needs the span you copied from the page", 'set "span"')
    passages = [p for p in span.split(" ... ") if p.strip()]
    patch["sha256"] = quotes.check_read(ctx, passages, patch.get("quote", record.get("quote")), RAW_THEN)
