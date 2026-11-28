"""For each herdr terminal address given, find its Claude Code session and print, as JSON,
when the session last called the API (ms), how big its context was (tokens) and the cache TTL.

  python3 -I cache.py t12b t1jf ...  ->  {"t12b": {"at": 1795..., "ctx": 95377, "ttl": 3600000}, ...}

terminal --hc get--> foreground pid --~/.claude/sessions/<pid>.json--> sessionId
         --~/.claude/projects/*/<sessionId>.jsonl--> last main-thread assistant usage.
Addresses that aren't a Claude Code session (or fail) are left out.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime

HOME = os.path.expanduser("~")
HC = shutil.which("hc") or os.path.join(HOME, ".local/bin/hc")
TAIL = 1 << 20  # read at most the last 1 MiB of a transcript


def session_of(addr):
    out = subprocess.run([HC, "get", addr, "--json"], capture_output=True, text=True, timeout=5).stdout
    pid = (json.loads(out).get("foreground") or {}).get("pid")
    if not pid:
        return None
    with open(os.path.join(HOME, ".claude/sessions", f"{pid}.json")) as f:
        return json.load(f).get("sessionId")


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
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - TAIL))
        lines = f.read().split(b"\n")
    found = None
    for raw in reversed(lines):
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
            sid = session_of(addr)
            if not sid:
                continue
            files = glob.glob(os.path.join(HOME, ".claude/projects/*", f"{sid}.jsonl"))
            if not files:
                continue
            info = last_usage(max(files, key=os.path.getmtime))
            if info:
                result[addr] = info
        except Exception:
            continue
    print(json.dumps(result))


main()
