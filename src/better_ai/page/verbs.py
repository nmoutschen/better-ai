"""The verbs an agent runs on a page's conversation and files; `serve` is in server.py."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request

from .. import cli, paths
from ..paths import Refused, Unit
from .conversation import (
    LINE,
    SEEN,
    TOKEN_HEADER,
    Conversation,
    address_of,
    folder_gone,
    from_user,
    load_docs,
    open_items,
    terminal_text,
    token_of,
    too_long,
)
from .pages import spec_of, static_page, use_theme, with_old_note

WAIT_DEFAULT = 600  # seconds `wait` waits, in every skill
START_GRACE = 30  # seconds `wait` gives a `serve` started with it to check the records and open the page
STATES = ("seen", "asked", "working", "done", "accepted")  # `accepted` is written as its own event, `accepted`
REPLY_STATES = ("done", "asked", "working")


def terminal_json(value) -> str:
    """JSON for a terminal: readable, and escaped where UTF-8 cannot hold a character (a lone surrogate), so printing
    it never fails."""
    text = json.dumps(value, ensure_ascii=False)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(value)
    return text


# ---------------------------------------------------------------- the verbs


def _unit(args: argparse.Namespace, run: cli.Run) -> Unit:
    return paths.resolve_unit(args.unit, run.skill)


def _conversation(run: cli.Run, unit: Unit) -> Conversation:
    return Conversation(unit, spec_of(run.skill), load_docs(run.skill))


def _unit_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("unit", help="the unit whose page it is, such as .code/my-change")


def _text(run: cli.Run, what: str) -> str:
    text = run.stdin_text().strip()
    if not text:
        raise Refused(f"{what}: no text on stdin. Pipe the text in, such as `printf '%s' \"...\" | <command>`")
    return text


def _check_length(what: str, text: str) -> str:
    problem = too_long(len(text.encode("utf-8", "surrogatepass")))
    if problem:
        raise paths.refusal(what, problem, "send it in parts, or save it as a file and name the file")
    return text


def _wait_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("--timeout", type=float, default=WAIT_DEFAULT, help=f"seconds to wait (default {WAIT_DEFAULT})")


@cli.verb(
    "wait", help="wait for the user's next actions on the served page, print them and exit", arguments=_wait_arguments
)
def wait(args: argparse.Namespace, run: cli.Run) -> int:
    """Print the user's events the agent has not seen yet, one JSON line each with its line in the log as `_i` (what the
    agent passes as `--read`), waiting for the page to receive one. Exit 3 when none came in time.

    An agent starts `serve` and `wait` together, so until a server first answers, `wait` tries again for START_GRACE
    seconds: the address file may not be there yet, or be the one a killed server left. A server that ends because the
    unit stopped is the normal end of the page, not a refusal.

    A log shorter than the saved place is not the log that place was in: `wait` starts from the beginning of it, since a
    message shown twice costs less than one never shown."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    seen = conv.seen()
    started = time.time()
    deadline = started + args.timeout
    tried, connected, refused = False, False, None
    while not tried or time.time() < deadline:
        tried = True
        # The first request is short, so a server that ends soon after is known to have been there.
        seconds = max(1, int(deadline - time.time())) if connected else 1
        try:
            total = _long_poll(conv, seen, seconds)
        except Refused as error:
            _refuse_gone(unit)
            if conv.spec.stopped and conv.spec.stopped(unit):
                run.out(
                    f"{unit.label} stopped, so its page is no longer served. Do not start wait again. "
                    f"Run pending {unit.label} to see what is still open."
                )
                return 0
            if connected or time.time() - started > START_GRACE:
                raise
            refused = error
            time.sleep(0.2)
            continue
        connected = True
        if total < seen:
            _refuse_gone(unit)
            seen = 0
            paths.write_state(unit, SEEN, b"0")
        if total <= seen:
            continue
        events = conv.events()[seen:total]
        new = [json.dumps({**e, LINE: n}) for n, e in enumerate(events, start=seen) if from_user(e)]
        paths.write_state(unit, SEEN, str(total).encode())
        seen = total
        if new:
            run.out("\n".join(new))
            return 0
    if refused and not connected:
        raise refused
    raise cli.TimedOut("no new action before the timeout (not a failure)")


def _refuse_gone(unit: Unit) -> None:
    if folder_gone(unit):
        raise paths.refusal(unit.label, "its folder is gone, so its page is no longer served")


def _long_poll(conv: Conversation, seen: int, seconds: int) -> int:
    """Ask the served page for the number of events once it is not `seen`, or a refusal that says why no
    server answers. The address and the token are read each time: a server that starts writes new ones."""
    label = conv.unit.label
    address = address_of(conv.unit)
    if address is None:
        raise paths.refusal(label, "no page is served", f"run serve {label} first")
    token = token_of(conv.unit)
    headers = {TOKEN_HEADER: token} if token else {}
    request = urllib.request.Request(f"{address}wait?after={seen}&seconds={seconds}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(response.read())
    except (OSError, ValueError) as error:
        denied = isinstance(error, urllib.error.HTTPError) and error.code == 401
        reason = "does not accept this token" if denied else "is not answering"
        raise paths.refusal(label, f"the page's server {reason}", f"run serve {label} again") from None


def _line(value: str) -> int:
    if not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a line of the log: {value!r}")
    return int(value)


def _read_argument(parser: argparse.ArgumentParser, needed: str) -> None:
    parser.add_argument(
        "--read",
        type=_line,
        metavar="N",
        help=f"the line of the last event you read: the `_i` of the last line wait or serve printed, or the number"
        f" pending printed last; {needed}. Refused when the user wrote in the thread after it",
    )


def _reply_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("--to", help="the id of the item it answers; the item's status is set in the same write")
    parser.add_argument(
        "--state",
        choices=REPLY_STATES,
        default="done",
        help="the status of the thread it answers: done (default), asked when the reply asks the user back, or working;"
        " without --to, asked posts it as a question and the rest as a report",
    )
    _read_argument(parser, "needed with --to")
    parser.add_argument("--by", help="the agent's name, if not the page's role name")


@cli.verb(
    "reply",
    help="show a reply from the agent in the page; the text is on stdin",
    arguments=_reply_arguments,
)
def reply(args: argparse.Namespace, run: cli.Run) -> int:
    """Show the agent's reply in the page's conversation, in the thread it answers, with the thread's status. Without
    `--to` it starts a thread: a question with `--state asked` (the user's turn), else a report, written with its own done
    status (its own line as `read`), so it stays in Open until the user's ✓ (D13). Under a thread it
    needs `--read`, and is refused when the user wrote in the thread after it (D12). It works without a server, so a
    resumed run can answer what the user wrote while no agent was running."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    by = paths.check_by(args.by) if args.by else conv.agent
    text = _check_length(f"{unit.label}: reply", _text(run, f"{unit.label}: reply"))
    ident = "r-" + str(time.time_ns())
    events = [{"type": "reply", "by": by, "id": ident, "text": text, "to": args.to}]
    read = {} if args.read is None else {"read": args.read}
    if args.to is not None:
        target = conv.target_of(args.to)
        conv.known([target], started=True)
        read = {"read": conv.unread(conv.events(), [target], args.read, "reply --to")}
        events.append({"type": "status", "by": by, "to": target, "status": args.state, **read})
    elif args.state == "asked":  # a question of its own: the user's turn; any other message of its own is a report
        events.append({"type": "status", "by": by, "to": ident, "status": "asked", **read})
    else:  # a report: done by the agent, with its own line as read, so the user's check closes it (an old one is closed)
        events.append({"type": "status", "by": by, "to": ident, "status": "done", "read": len(conv.lines())})
    conv.write(*events)
    run.out("Reply shown in the page." if conv.answering() else "Reply saved; the page shows it when served.")
    return 0


def _status_arguments(parser: argparse.ArgumentParser) -> None:
    _unit_argument(parser)
    parser.add_argument("state", choices=STATES)
    parser.add_argument("ids", nargs="+", help="the ids of the user's items, or of a message the agent sent on its own")
    parser.add_argument("--text", action="store_true", help="read the user's words from stdin; needed for accepted")
    _read_argument(parser, "needed for every state but accepted")
    parser.add_argument("--by", help="the agent's name, if not the page's role name")


@cli.verb(
    "status",
    help="set threads seen, asked, working or done, or record the user's acceptance in words",
    arguments=_status_arguments,
)
def status(args: argparse.Namespace, run: cli.Run) -> int:
    """Mark threads as seen, asked, working or done, by the id of the user's item or of a message the agent sent on its
    own (`reply` without `--to`). Each status carries `read`, the line of the last event the agent read, which it passes
    as `--read`: the status is refused when the user wrote in one of the threads after that line (D12). Accepted
    records an acceptance the user gave in words, the same as the page's Accept button, as an `accepted` event with
    those words (on stdin, with `--text`)."""
    unit = _unit(args, run)
    conv = _conversation(run, unit)
    by = paths.check_by(args.by) if args.by else conv.agent
    words = None
    if args.text:
        words = _check_length(f"{unit.label}: status", run.stdin_text().strip())
    if args.state == "accepted" and not words:
        raise paths.refusal(
            unit.label, "accepted needs the user's words that accept it", "pass them on stdin with --text"
        )
    events = conv.events()
    owned = {
        e.get("id") for e in events if e.get("type") in conv.items and not (e.get("type") == "note" and e.get("to"))
    }
    # An answer under one of the user's items is part of it; an answer to the agent's own message is an item.
    answers = {e.get("id"): e.get("to") for e in events if e.get("type") == "note" and e.get("to") in owned}
    misplaced = [i for i in args.ids if i in answers]
    if misplaced:  # an answer is part of the item it answers, which carries the state
        raise paths.refusal(
            unit.label,
            ", ".join(f"{terminal_text(i)} answers {terminal_text(answers[i])}" for i in misplaced),
            "mark the item it answers instead",
        )
    conv.known(args.ids, started=True)
    if args.state == "accepted":  # the user's own act, in their words: no reading of the agent's to check
        conv.write(*({"type": "accepted", "by": by, "to": i, "text": words} for i in args.ids))
    else:
        read = conv.unread(events, args.ids, args.read, "status")
        conv.write(*({"type": "status", "by": by, "to": i, "status": args.state, "read": read} for i in args.ids))
    run.out(f"Marked {args.state}: {terminal_text(', '.join(args.ids))}")
    return 0


@cli.verb("pending", help="list the threads that are the agent's turn", arguments=_unit_argument)
def pending(args: argparse.Namespace, run: cli.Run) -> int:
    """Print each thread that is the agent's turn, the event that started it in its latest form, with its step as
    `status` (`new`, `seen` or `working`) and the messages under it, so work can resume after an interruption. A thread
    waiting on the user (`asked`) or done is not listed. `open_items` holds the rules. The last line gives the line of
    the last event it read, which the agent passes to `status` and `reply --to` as `--read`."""
    conv = _conversation(run, _unit(args, run))
    events = conv.events()
    found = open_items(events, conv.items, conv.agent)
    for e, _, extra in found:
        rest = {k: v for k, v in extra.items() if k not in ("step", "closed_by_user")}
        run.out(terminal_json({**e, "status": extra["step"], **rest}))
    last = len(events) - 1
    run.out(f"{len(found)} not done." + (f" Pass --read {last} to status and reply." if last >= 0 else ""))
    return 0


@cli.verb("theme", help="name the brand theme that applies here, or n14n, and report its colour pairs under 4.5:1")
def show_theme(args: argparse.Namespace, run: cli.Run) -> int:
    active = use_theme(run)
    run.out(f"theme: {active.path}" if active.path else "theme: n14n (no .better/theme.json here, and no user theme)")
    for role, font in active.fonts.items():
        run.out(f"{role}: {font.family}" + (f", linked from {font.url} in exports" if font.url else ""))
    return cli.EXIT_DONE


# show-better has its own `render`: it checks a canvas spec and prints text as well as a page.
@cli.verb(
    "render",
    help="write the unit's page as one static file, with its data in it, so it opens without a server",
    arguments=_unit_argument,
    # discover-better is live only: a static copy would keep words a redact removes.
    skills=("architect-better", "code-better", "design-better", "research-better"),
)
def render(args: argparse.Namespace, run: cli.Run) -> int:
    unit = _unit(args, run)
    use_theme(run)
    spec = spec_of(run.skill)
    data = spec.static_data(unit, run) if spec.static_data else spec.load(unit)
    paths.write_atomic(unit, spec.rendered, with_old_note(unit, static_page(spec, data)).encode("utf-8"))
    run.out(str(unit.target(spec.rendered)))
    return cli.EXIT_DONE
