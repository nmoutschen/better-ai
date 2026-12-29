"""The live page: one server, one conversation log and one set of verbs for every skill.

A page talks to the agent through `conversation.jsonl` in its unit. `serve` shows the page and takes what the user sends;
the agent reads it with `wait`, answers with `reply` and `status`, and lists what is still open with `pending`. The five
verbs are registered here for every skill; what differs between skills is a `PageSpec`, which the skill's package
registers with `register(SKILL, PageSpec(...))` when it is imported:

- `skill`, `heading(data)`: the skill's name, which picks the banner's mark and name (page/banner.py), and the function
  that gives the banner's title and sub-title from the page's data; the server adds them to the data as `heading`;
- `title`, `agent`: the page's title before its data arrives, and the agent's role name (such as "coordinator"), which the shared "not watching" and
  "closed" strips and the thread say;
- `main`: the bundled HTML of the page's main section (a name under `better_ai/`, such as "research/board.html");
- `aside`: optional bundled HTML put at the top of the side column, above the conversation;
- `assets`, `css`, `js`: the fixed table of files the page serves, by URL path (`{"/board.js": "research/board.js"}`),
  and which of them the shell links; no other path is served. `js` may also list a shared script of SHARED_SCRIPTS,
  such as "/viewport.js", the shared pan and zoom;
- `capabilities`: the shared parts of the page it uses, from CAPABILITIES; the server accepts the events of those and
  refuses any other (so `approve` only on a page that declares it);
- `methods`, `items`: events a page may send that no capability names, and the events the agent tracks with a status
  (by default: notes, and the events of the declared capabilities that ask for an answer);
- `events`: the file name of the page's own events schema, in its package's `schemas/` folder;
- `load(unit)`: the page's data, a JSON object, served at `/data` (with `listening`, `now` and `quiet_after` added);
- `rendered`, `static_data(unit, run)`: the `render` verb writes the page as one static file, `rendered` (a path
  in the unit; it prints the file's path), with `static_data` (default: `load`) embedded; the hook may refuse, warn on `run.err` or write other
  files first (the architect's SVGs);
- `downloads`: optional, URL path to a function of the unit that returns `(file name, bytes)`: served behind the token
  as an attachment with that name (show-better's `/export`); the function raises `Refused` to answer 409 with its words;
- `revision(unit)`, `stopped(unit)`, `tick(unit, conversation)`: optional. A page reloads itself when `/rev` changes;
  `serve` ends `--linger` seconds after `stopped` becomes true; `tick` runs every TICK seconds (one) while serving;
- `keep_data`: `load` reads nothing but the unit's files, or what may be shown KEEP seconds late: a page that polls /data
  is then given the same data until a file of the unit changes, for at most KEEP seconds;
- `old_count(unit)`: optional, the number of old-format lines (default: `old_format_count`, which checks every record of
  the unit), for a page that knows it from what it has read;
- `problems(unit)`: optional, with `old_count`: the errors of the unit's records, for a page that keeps what it read, so
  that `serve` does not check every record once for its warnings and once more for the page.

`serve` ends by itself when its unit's folder is gone, and after IDLE seconds in which neither a page nor a `wait` was
connected, in every skill.

`serve` makes a random token, keeps it in the unit's `.server-token` (private to the user) and gives it to the browser
only in the fragment of the address it opens (`#t=...`, which a browser does not send). `/rpc`, `/data`, `/events` and
`/wait` need it in the `X-Page-Token` header; `wait` reads it from the file. The shell, its files and `/listening` do not.

The shell (`shell.html`) is filled only with bundled files and `html.escape`d constants, never with record data.
"""

from __future__ import annotations

from .conversation import (
    ADDRESS,
    COMMON,
    CONTROL,
    FINISHED,
    LINE,
    LISTEN_GAP,
    LOG,
    MAX_BODY,
    NO_TOKEN,
    SEEN,
    TOKEN,
    TOKEN_HEADER,
    UNKNOWN_METHOD,
    Conversation,
    EventError,
    address_of,
    all_items,
    folder_gone,
    from_user,
    load_docs,
    log_records,
    now,
    open_items,
    served,
    terminal_text,
    threads,
    token_of,
    too_long,
)
from .server import (
    BUG_TEXT,
    IDLE,
    KEEP,
    OUT_OF_DATE,
    POLL,
    SERVE_GUARDS,
    TICK,
    Handler,
    Kept,
    answers_any_failure,
    make_server,
    page_url,
    publish,
    revision_of,
    rpc_error,
    serve,
    serve_guard,
    server_pid,
    stop_like_ctrl_c,
    unit_files,
    unpublish,
)
from .shell import (
    CAPABILITIES,
    CONTENT_TYPES,
    OLD_NOTE,
    PAGES,
    QUIET_AFTER,
    SHARED_ASSETS,
    SHARED_SCRIPTS,
    THEME_URL,
    PageSpec,
    last_word,
    last_words,
    old_count_of,
    old_format_count,
    old_note_text,
    page_data,
    register,
    shell,
    spec_of,
    static_page,
    use_theme,
    with_old_note,
)
from .verbs import (
    REPLY_STATES,
    START_GRACE,
    STATES,
    WAIT_DEFAULT,
    pending,
    render,
    reply,
    show_theme,
    status,
    terminal_json,
    wait,
)

__all__ = [
    "ADDRESS",
    "BUG_TEXT",
    "CAPABILITIES",
    "COMMON",
    "CONTENT_TYPES",
    "CONTROL",
    "Conversation",
    "EventError",
    "FINISHED",
    "Handler",
    "IDLE",
    "KEEP",
    "Kept",
    "LINE",
    "LISTEN_GAP",
    "LOG",
    "MAX_BODY",
    "NO_TOKEN",
    "OLD_NOTE",
    "OUT_OF_DATE",
    "PAGES",
    "POLL",
    "PageSpec",
    "QUIET_AFTER",
    "REPLY_STATES",
    "SEEN",
    "SERVE_GUARDS",
    "SHARED_ASSETS",
    "SHARED_SCRIPTS",
    "START_GRACE",
    "STATES",
    "THEME_URL",
    "TICK",
    "TOKEN",
    "TOKEN_HEADER",
    "UNKNOWN_METHOD",
    "WAIT_DEFAULT",
    "address_of",
    "all_items",
    "answers_any_failure",
    "folder_gone",
    "from_user",
    "last_word",
    "last_words",
    "load_docs",
    "log_records",
    "make_server",
    "now",
    "old_count_of",
    "old_format_count",
    "old_note_text",
    "open_items",
    "page_data",
    "page_url",
    "pending",
    "publish",
    "register",
    "render",
    "reply",
    "revision_of",
    "rpc_error",
    "serve",
    "serve_guard",
    "served",
    "server_pid",
    "shell",
    "show_theme",
    "spec_of",
    "static_page",
    "status",
    "stop_like_ctrl_c",
    "terminal_json",
    "terminal_text",
    "threads",
    "token_of",
    "too_long",
    "unit_files",
    "unpublish",
    "use_theme",
    "wait",
    "with_old_note",
]
