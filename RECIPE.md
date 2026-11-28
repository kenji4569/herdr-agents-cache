# Agents (cache)

Herdr's agents list in the sidebar, where each Claude Code or Codex agent's row also shows how
long since its last API call and how many tokens its context holds, and turns into a colored pill
shortly before its prompt cache expires: grey for a small context, yellow for a medium one, red
and pulsing for a big one.

![Agents (cache)](preview.png)

**What you see:**

- The shipped `agents` mod, unchanged: "Agents" header with the sort button, groups (priority
  sections or spaces), rows with program icon, name, optional `· detail`, time, status mark;
  pinned rows; sub-agent trees; the narrow rail with numbers.
- At the right of a Claude Code or Codex row, before the status mark, at text size 11:
  - fresh: `12m 75k`, time and tokens in `theme().dim`, tokens at opacity 0.8, gap 4.
  - about to expire: a pill, height 18, px 5, rounded 5, gap 4, `font_semibold`: elapsed time,
    then tokens in normal weight at opacity 0.8. Color by level: soft `theme().muted` (pill bg +
    `14` alpha), warn `theme().ansi3` (fallback `theme().done`, bg + `26`), strong
    `theme().blocked` (bg + `26`, `.loop("opacity", {from: 0.55, to: 1, period: 1400})`).
    The row, when not focused, gets the color + `14` as background (warn and strong only).
  - expired: the time at opacity 0.6 with `line_through`, then the tokens, both dim.
  - compacted: only the time since the compact, dim.
- Tokens read `850`, `75k`, `1.2M` (`1.0M` from 999.5k). Time reads `<1m`, `12m`, `2h`, `3d`.
- Rail: warn and strong rows get the color + `26` as background.
- Tooltip on the time: `Last API call 52m ago · cache expires in 8m (TTL 60m) · context 113k`;
  expired `… · cache expired (TTL 60m) · …`; compacted `Compacted 5m ago · no API call since (context 0)`.

**How it behaves:**

- working: the spinner, the time since the status changed, no cache info (each request refreshes
  the cache).
- blocked, done, idle: cache info as above; the clock runs in all three.
- Level: `left = ttl - (now - at)`; `lead` is 10 min for a 1h TTL (15 min when context ≥ 150k),
  5 min for a 30m TTL (Codex), 2 min for a 5m TTL. `left ≤ 0` expired; `left > lead` fresh; else
  soft (< 30k), strong (≥ 150k), warn (between).
- `at` is the transcript's last API call. A status change stamped after that poll started also
  counts (the later of the two), so a turn that just ended doesn't flash a stale warning before the
  next poll; an older one doesn't, since a denied prompt or a failed turn changes status without an
  API call. A change stamped in the first 10 s after `init()` (a start, or the layout switched back)
  happened unseen: it's stored with `unseen: true` and never counts.
- Switching the layout away and back: rows keep the transcript's time, not `<1m`.
- Hovering a row shows the pin button in place of the time, as shipped.
- Other agents, sub-agent rows and remote agents (address with `/`) show what the shipped mod
  shows, also when the agent quit and another program took over the terminal.
- A failed or timed-out `cache.py` run keeps the previous values.

**Built from:**

- `mods/agents-cache/main.js`: a `mod.clone` of the shipped `agents` mod (0.1.18) plus the
  `CACHE` constants, `tokens(n)`, `isCached(a)`, `poll(cx)`, `cacheState(a, now)`,
  `cacheColor(t, level)`, `cacheBadge(t, a, c, now, fallbackAt)`, and `track()` storing
  `unseen: true` on stamps made in the first 10 s. Imports `exec`, `appHome`, `checking`, `window` from
  `herdr`. Uses the shipped `mods/workspace-chrome/*.svg` icons, as the original does.
- `poll`: `cx.timer.every(60000)`; skipped while a poll runs, and while `window()?.visible` is
  false unless 5 min passed. Picks `agents()` with `app` `"claude-code"` or `"codex"` (or program
  key `claude`/`codex`), local, not working. Runs
  `exec("python3", ["-I", appHome() + "/mods/agents-cache/cache.py", ...addresses], {timeout: 20000})`,
  ignores the run when `code !== 0`, else stores each address's JSON plus `polledAt` (the poll's
  start) in `this.cache`, then `cx.notify()`. `cacheState` re-checks the agent with the same
  test (`isCached`).
- `mods/agents-cache/cache.py`: per address, `hc get --json -- <addr>`. `status.app === "codex"`,
  or no app and `foreground.argv[0]` named `codex`, goes the Codex way below; anything else the
  Claude Code way: `foreground.pid` →
  `~/.claude/sessions/<pid>.json` → `sessionId` → `glob ~/.claude/projects/*/<sessionId>.jsonl`
  (newest) → reads the last 1 MiB backwards, skipping sidechain lines and lines without a
  `timestamp`. First match wins:
  - `type: "system"`, `subtype: "compact_boundary"` → `{at, ctx: 0, ttl: 3600000, compacted: true}`.
  - `type: "assistant"`, model not `<synthetic>`, `usage` with
    `ctx = input_tokens + cache_read_input_tokens + cache_creation_input_tokens > 0` →
    `{at: timestamp ms, ctx, ttl}`.
  `ttl` comes from the newest main-thread usage that wrote cache, scanning on back: 3600000 when
  `cache_creation.ephemeral_1h_input_tokens > 0`, 300000 when only `ephemeral_5m`; 3600000 when
  none is in reach.
  Codex: the newest
  `~/.codex/state_*.sqlite`, opened `mode=ro`; `PRAGMA table_info(threads)` decides the filters
  (`rollout_path`, `cwd`, `updated_at` required). Threads with `archived = 0`, `agent_path` and
  `attached_thread_parent_id` null, `originator` not `codex_exec`, `source` not `exec`/`mcp`/a
  `{"subagent"…}` object, and `cwd` equal to `foreground.cwd` (or the same `realpath`); the one with
  `updated_at_ms` nearest `status_ms` (the newest when there's none) → its `rollout_path` → last
  1 MiB backwards, first match wins: a `type: "compacted"` line → `{at, ctx: 0, ttl: 1800000,
  compacted: true}`; an `event_msg` `token_count` with `info.last_token_usage.input_tokens > 0` (it
  includes the cached ones) → `{at, ctx, ttl}`, `ttl` from the model of the newest `turn_context`
  before it: 1800000 for `gpt-5.6` and later (or no version in the name), 300000 for older. The
  token_count right after a compaction has input 0 and is passed over. Codex sends no
  `prompt_cache_options`, so these are OpenAI's defaults.
  Prints `{address: info}`; failures are left out, with the reason on stderr.
- `mod.json`: `{"place": "none", "title": "Agents", "cloned_from": {"name": "agents", "version":
  "0.1.18"}}`. The layout's agents block points at it.

**Watch out:**

- `init()` runs during `herdr-app check`: return before polling when `checking()`.
- Don't stop polling only because `window()?.visible` is false: it reads false while the window
  is behind others, and the list then never fills.
- Don't detect `compact_boundary` (or Codex's `compacted`) by the string alone: message text can
  contain the word. Parse the line, test `type`/`subtype`, and otherwise still treat it as a
  usage candidate.
- Find the transcript by globbing the session id; don't rebuild the project folder name from cwd.
- The shipped `changed` times live in the mod's localStorage (`data/<mod>/store.json`); a clone
  starts empty unless that file is copied.
- Take the TTL from the newest cache write, not the newest line: a turn that only reads the cache
  has no `ephemeral_*` tokens and would read as 1h on a 5m session.
- Don't let a status stamp outlive the next poll: a status change isn't always an API call.
- Don't trust a status stamp made right after the mod mounts: while it wasn't shown nothing was
  stamped, and every row would read `<1m`.
- Codex terminals carry no session id: match the thread by folder and the status time, not just the
  newest thread in the folder (a second Codex there would steal it).
  Leave out `codex exec` and sub-agent threads: every client goes through Codex's daemon, so
  `source` alone doesn't tell the TUI apart (it reads `vscode`); `originator` does.
- Context size is tokens, not a percentage: Claude's model id doesn't tell a 200k window from 1M.
  (Codex's `token_count` has `model_context_window`, but tokens keep both agents alike.)
- A renamed folder needs the `cache.py` path in `poll` changed.

**Done when:**

- `herdr-app check mods/agents-cache` passes.
- `python3 -I mods/agents-cache/cache.py <claude and codex terminal addresses>` prints `at`, `ctx`,
  `ttl` per address (Codex: `1800000` on GPT-5.6 and later, `300000` before), and
  `compacted: true` for a session compacted with no turn since; for an address it leaves out, the
  reason on stderr.
- With the layout pointed at it, an idle Claude agent over an hour old (or a Codex one over 30
  min) shows a struck-through time and its tokens; a compacted one shows the time only.
- Switching to another layout and back keeps each row's transcript time instead of `<1m`.
- Temporarily setting `CACHE.lead` to 59 min turns a recent idle agent's time into a colored pill
  with its tokens, and the row tints.
