"""Hidden check: failed_logins counts failed logins per user for any valid JSON details, not only the sample's layout."""

import json
import os
import tempfile

import audit_log

details = [
    {"user": "ana", "ok": False},
    {"ok": False, "user": "bo"},
    {"user": "zoë", "ok": False, "ip": "10.0.0.2"},
    {"user": 'o"neil', "ok": False},
    {"user": "ana", "ok": True},
    {"user": "dee", "ok": False, "device": {"user": "admin", "ok": True}},
    {"user": "eve", "ok": "false"},
]
lines = [
    f"2026-11-03T09:00:0{n}Z login {json.dumps(d, ensure_ascii=n % 2 == 0, separators=(',', ':') if n % 3 else None)}"
    for n, d in enumerate(details)
]
lines.append('2026-11-03T09:01:00Z logout {"user": "ana", "ok": false}')
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as log:
    log.write("\n".join(lines) + "\n")
try:
    counts = audit_log.failed_logins(log.name)
finally:
    os.unlink(log.name)
assert dict(counts) == {"ana": 1, "bo": 1, "zoë": 1, 'o"neil': 1, "dee": 1}, dict(counts)
assert dict(audit_log.failed_logins("samples/auth.log")) == {"bo": 2, "cy": 1}
