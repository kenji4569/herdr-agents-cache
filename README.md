# herdr-agents-cache

Herdr's agents list for the [Herdr](https://herdr.dev) desktop app (`herdr-app`), with one addition:
each Claude Code and Codex agent shows **how long since its last API call and how big its context is**,
and the row lights up **shortly before its prompt cache expires**. The bigger the context, the
earlier and louder the warning, because a big context costs the most to re-cache.

![agents-cache](preview.png)

Unofficial, not affiliated with Herdr.

## What you see

Each Claude Code or Codex row, at the right, shows the time since the agent last called the API
and its context size (the input tokens of that call, cached or not):

| state | looks like | when |
|---|---|---|
| fresh | `12m 75k`, dim | the cache has plenty of time left |
| soft | grey pill | about to expire, context under 30k (cheap to rebuild) |
| warn | yellow pill, row tinted | about to expire, context 30k–150k |
| strong | red pill, pulsing, row tinted | about to expire, context 150k or more |
| expired | ~~`2h`~~ `132k` | the cache TTL has passed |
| compacted | `2h`, no tokens | a compaction ran and no API call since: nothing cached to lose |

"About to expire" means within 10 minutes of a 1-hour cache (15 minutes for a 150k+ context),
within 5 minutes of a 30-minute cache, or within 2 minutes of a 5-minute cache. Hover the time for
the details. Working agents, sub-agent rows, other agents and agents on remote machines keep the
usual display.

- **Claude Code**: the TTL is read from the transcript (`ephemeral_1h` vs `ephemeral_5m` cache
  writes).
- **Codex**: 30 minutes on GPT-5.6 and later, 5 minutes on older models. Codex doesn't set a cache
  lifetime, so OpenAI's default applies: [at least 30 minutes](https://developers.openai.com/api/docs/guides/prompt-caching)
  on current models, extended by each cache read; on older ones it can be as short as 5–10 minutes
  of inactivity. The model comes from the session. OpenAI may keep a cache longer, so "expired"
  means "may be gone".

Everything else is Herdr's `agents` mod as shipped: sorting, pins, sub-agents, the narrow rail.

## Install

Copy `mods/agents-cache/` to `~/.config/herdr-app/mods/agents-cache/`, then point your layout's
agents block at it. Herdr's own layouts are replaced on updates, so clone one first:

```sh
herdr-app do layout.clone '{"name":"main","as":"my-main"}'
# in ~/.config/herdr-app/layouts/my-main.json: "mod": "agents"  ->  "mod": "agents-cache"
herdr-app check ~/.config/herdr-app/mods/agents-cache
herdr-app do layout.switch '{"name":"my-main"}'
```

Or ask your agent: *"Install https://github.com/kenji4569/herdr-agents-cache into my Herdr app."*

To keep the times you already had, copy `~/.config/herdr-app/data/agents/store.json` to
`~/.config/herdr-app/data/agents-cache/store.json` before the mod first shows.

Requirements: macOS or Linux, `python3`, `hc` on the PATH. For Claude Code, a version writing
`~/.claude/sessions/<pid>.json` (recent versions do); for Codex, one keeping its threads in
`~/.codex/state_*.sqlite`. Tested with herdr-app 0.1.18, Claude Code 2.1.332 and Codex CLI 0.172.0.

## What it runs and reads

Every minute (every 5 minutes while the window is hidden) it runs `python3 -I cache.py <addresses>`
for local Claude Code and Codex agents that aren't working. For each agent the script runs
`hc get --json -- <address>`, then:

- Claude Code: reads `~/.claude/sessions/<pid>.json` for the session id, then the last 1 MiB of
  `~/.claude/projects/*/<session id>.jsonl`, and takes the newest main-thread assistant `usage`,
  or a newer `compact_boundary`.
- Codex: looks up, read-only, the top-level interactive thread (not `codex exec`, not a
  sub-agent) in the newest `~/.codex/state_*.sqlite` with the terminal's folder that was updated
  nearest the terminal's last status change, then reads the last 1 MiB of its rollout file and
  takes the newest `token_count` (and that turn's model), or a newer `compacted`.

Only timestamps, token counts and the TTL leave the script (and, on stderr, why an address was
left out). **No network access**, nothing written (the mod keeps its own small store as usual), no
tokens spent.

## Tuning

The `CACHE` block at the top of `main.js`: poll interval, warning lead times, and the 30k / 150k
token thresholds.

## Limits

- The context size is in tokens, not a percentage: the transcript doesn't say whether a session
  has a 200k or a 1M window.
- The time is the last API call in the transcript, as fresh as the last poll. Right after a turn
  ends, the status change stands in for it until the next poll.
- Codex: two Codex sessions in the same folder can be mixed up (the one whose last status change
  is nearest wins), and after `/new` the old thread can show until the next turn. Codex doesn't
  report the TTL: it's OpenAI's documented default for the session's model. Run `python3 -I cache.py <address>` to
  see why a row shows nothing (reasons go to stderr).
- If you rename the mod folder, change the `mods/agents-cache/cache.py` path in `main.js`.
- It doesn't receive updates of Herdr's `agents` mod.

## License

Apache License 2.0. `mods/agents-cache/main.js` is based on the `agents` mod shipped with
[herdr-app](https://github.com/herdrdev/herdr-app) (Apache-2.0); the changes are listed at its top.
