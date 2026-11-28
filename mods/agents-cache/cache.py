"""For each herdr terminal address given, find its Claude Code or Codex session and print, as JSON,
when the session last called the API (ms), how big its context was (tokens) and the cache TTL.

  python3 -I cache.py t12b t1jf ...  ->  {"t12b": {"at": 1795..., "ctx": 95377, "ttl": 3600000}, ...}

Claude Code: terminal --hc get--> foreground pid --~/.claude/sessions/<pid>.json--> sessionId
             --~/.claude/projects/*/<sessionId>.jsonl--> last main-thread assistant usage.
Codex:       terminal --hc get--> cwd, last status change --~/.codex/state_5.sqlite threads-->
             the top-level thread in that cwd updated nearest that time --rollout--> last token_count.
Addresses that aren't one of these (or fail) are left out. Nothing is written.
"""

import glob
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime

HOME = os.path.expanduser("~")
HC = shutil.which("hc") or os.path.join(HOME, ".local/bin/hc")
TAIL = 1 << 20  # read at most the last 1 MiB of a transcript
# Codex sets no cache lifetime, so OpenAI's default applies: at least 30 minutes on current models
# (refreshed by each read). Older models kept it for about as long in practice.
CODEX_TTL = 30 * 60000


def terminal(addr):
    out = subprocess.run([HC, "get", "--json", "--", addr], capture_output=True, text=True, timeout=5).stdout
    return json.loads(out)


def tail_lines(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - TAIL))
        return f.read().split(b"\n")


def claude_transcript(t):
    pid = (t.get("foreground") or {}).get("pid")
    if not pid:
        return None
    with open(os.path.join(HOME, ".claude/sessions", f"{pid}.json")) as f:
        sid = json.load(f).get("sessionId")
    files = glob.glob(os.path.join(HOME, ".claude/projects/*", f"{glob.escape(sid)}.jsonl")) if sid else []
    return max(files, key=os.path.getmtime) if files else None


def codex_rollout(t):
    cwd = (t.get("foreground") or {}).get("cwd") or t.get("cwd")
    when = t.get("status_ms") or 0
    if not cwd:
        return None
    db = sqlite3.connect(f"file:{os.path.join(HOME, '.codex/state_5.sqlite')}?mode=ro", uri=True, timeout=2)
    try:
        row = db.execute(
            "SELECT rollout_path FROM threads WHERE cwd = ? AND archived = 0 AND agent_path IS NULL"
            " AND attached_thread_parent_id IS NULL ORDER BY abs(coalesce(updated_at_ms, updated_at * 1000) - ?) LIMIT 1",
            (cwd, when),
        ).fetchone()
    finally:
        db.close()
    return row[0] if row else None


def codex_usage(path):
    for raw in reversed(tail_lines(path)):
        if b'"token_count"' not in raw and b'"compacted"' not in raw:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        at = ms(d)
        if at is None:
            continue
        if d.get("type") == "compacted":
            return {"at": at, "ctx": 0, "ttl": CODEX_TTL, "compacted": True}
        p = d.get("payload") or {}
        if d.get("type") != "event_msg" or p.get("type") != "token_count":
            continue
        u = (p.get("info") or {}).get("last_token_usage") or {}
        ctx = u.get("input_tokens") or 0  # includes cached_input_tokens
        if ctx:
            return {"at": at, "ctx": ctx, "ttl": CODEX_TTL}
    return None


def ms(d):
    """The line's timestamp in ms, or None."""
    try:
        return int(datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp() * 1000)
    except (KeyError, TypeError, ValueError):
        return None


def ttl_of(u):
    """The TTL a usage's cache write used, or None when it wrote nothing (a read-only turn)."""
    cc = u.get("cache_creation") or {}
    if (cc.get("ephemeral_1h_input_tokens") or 0) > 0:
        return 3600000
    if (cc.get("ephemeral_5m_input_tokens") or 0) > 0:
        return 300000
    return None


def last_usage(path):
    found = None
    for raw in reversed(tail_lines(path)):
        if b'"compact_boundary"' not in raw and b'"usage"' not in raw:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue  # the first, cut line
        if d.get("isSidechain"):
            continue
        if not found and d.get("type") == "system" and d.get("subtype") == "compact_boundary":
            at = ms(d)
            if at is not None:
                # Compacted with no API call since: nothing cached to lose, no context counted yet.
                return {"at": at, "ctx": 0, "ttl": 3600000, "compacted": True}
            continue
        if d.get("type") != "assistant":
            continue
        m = d.get("message") or {}
        u = m.get("usage") or {}
        if m.get("model") == "<synthetic>":
            continue
        if not found:
            ctx = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
            at = ms(d)
            if not ctx or at is None:
                continue
            found = {"at": at, "ctx": ctx}
        # The TTL is the newest cache write's: a turn that only read the cache doesn't say.
        ttl = ttl_of(u)
        if ttl:
            found["ttl"] = ttl
            return found
    if found:
        found["ttl"] = 3600000  # no cache write in reach (or none reported): assume Claude Code's default
    return found


def main():
    result = {}
    for addr in sys.argv[1:]:
        try:
            t = terminal(addr)
            app = (t.get("status") or {}).get("app")
            if app == "codex":
                path = codex_rollout(t)
                info = codex_usage(path) if path else None
            else:
                path = claude_transcript(t)
                info = last_usage(path) if path else None
            if info:
                result[addr] = info
        except Exception:
            continue
    print(json.dumps(result))


main()
