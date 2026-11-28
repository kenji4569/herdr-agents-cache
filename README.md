# herdr-agents-cache

Herdr's agents list for the [Herdr](https://herdr.dev) desktop app (`herdr-app`), with one addition:
each Claude Code agent shows **how long since its last API call and how big its context is**,
and the row lights up **shortly before its prompt cache expires**. The bigger the context, the
earlier and louder the warning, because a big context costs the most to re-cache.

![agents-cache](preview.png)

Unofficial, not affiliated with Herdr.

## What you see

Each Claude Code row, at the right, shows the time since the agent last called the API and its
context size (input + cache read + cache write tokens of that call):

| state | looks like | when |
|---|---|---|
| fresh | `12m 75k`, dim | the cache has plenty of time left |
| soft | grey pill | about to expire, context under 30k (cheap to rebuild) |
| warn | yellow pill, row tinted | about to expire, context 30k–150k |
| strong | red pill, pulsing, row tinted | about to expire, context 150k or more |
| expired | ~~`2h`~~ `132k` | the cache TTL has passed |
| compacted | `2h`, no tokens | `/compact` ran and no API call since: nothing cached to lose |

"About to expire" means within 10 minutes of a 1-hour cache (15 minutes for a 150k+ context), or
within 2 minutes of a 5-minute cache. The TTL is read from the transcript (`ephemeral_1h` vs
`ephemeral_5m` cache writes). Hover the time for the details. Working agents, other agents (Codex,
…) and agents on remote machines keep the usual display.

Everything else is Herdr's `agents` mod as shipped: sorting, pins, sub-agents, the narrow rail.

## Install

Copy `mods/agents-cache/` to `~/.config/herdr-app/mods/agents-cache/`, then point your layout's
agents block at it. Herdr's own layouts are replaced on updates, so clone one first:

```sh
herdr-app do layout.clone '{"name":"main","as":"my-main"}'
# in ~/.config/herdr-app/layouts/my-main.json: "mod": "agents"  ->  "mod": "agents-cache"
herdr-app check ~/.config/herdr-app/mods/agents-cache
```

Or ask your agent: *"Install https://github.com/kenji4569/herdr-agents-cache into my Herdr app."*

To keep the times you already had, copy `~/.config/herdr-app/data/agents/store.json` to
`~/.config/herdr-app/data/agents-cache/store.json` before the mod first shows.

Requirements: macOS or Linux, `python3`, `hc` on the PATH, Claude Code writing
`~/.claude/sessions/<pid>.json` (recent versions do).

## What it runs and reads

Every minute (every 5 minutes while the window is hidden) it runs `python3 -I cache.py <addresses>`
for local Claude Code agents that aren't working. For each agent the script:

1. runs `hc get <address> --json` for the agent's process id,
2. reads `~/.claude/sessions/<pid>.json` for the session id,
3. reads the last 1 MiB of `~/.claude/projects/*/<session id>.jsonl` and takes the newest
   main-thread assistant `usage`, or a newer `compact_boundary`.

Only timestamps, token counts and the TTL leave the script. **No network access**, no writes
outside the mod's own storage, no tokens spent.

## Tuning

The `CACHE` block at the top of `main.js`: poll interval, warning lead times, and the 30k / 150k
token thresholds.

## Limits

- The context size is in tokens, not a percentage: the transcript doesn't say whether a session
  has a 200k or a 1M window.
- The time comes from the transcript, so it's as fresh as the last poll (the last status change is
  used when it's newer, unless it was only noticed when the mod started).
- If you rename the mod folder, change the `mods/agents-cache/cache.py` path in `main.js`.
- It doesn't receive updates of Herdr's `agents` mod.

## License

Apache License 2.0. `mods/agents-cache/main.js` is based on the `agents` mod shipped with
[herdr-app](https://github.com/herdrdev/herdr-app) (Apache-2.0); the changes are listed at its top.
