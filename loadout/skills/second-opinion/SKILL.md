---
name: second-opinion
description: Get external AI opinions on a problem or question. Use when you want diverse perspectives from the agent CLIs you are not running (Claude, Codex, Antigravity, Pi, OpenCode, Droid).
compatibility: Requires pratfall (`prat`) 0.9.1 or newer on PATH plus at least one of claude, codex, antigravity (`agy`), pi, opencode or droid besides the one you are running as. The Pi advisor needs a Vercel AI Gateway key in `AI_GATEWAY_API_KEY`; the OpenCode advisor needs an OpenCode Go key in `OPENCODE_API_KEY`.
argument-hint: '[--light | --full] [--quick] [--timeout=SECONDS] [--words=500] <question or context>'
effort: high
---

# Second Opinion Command

Get input from the available independent advisors on the current problem or question. Consult the advisor CLIs you are *not* — from `claude`, `codex`, `antigravity`, `pi`, `opencode` and `droid`, skip whichever one you are running as. A light or full set of the rest is queried, depending on what is at stake. By default, iterates if responses lack confidence.

## Usage

```
/second-opinion <question or context>
/second-opinion --light <question>        # Fewer, cheaper advisors
/second-opinion --full <question>         # Every advisor at full strength
/second-opinion --quick <question>        # Single pass, no iteration
/second-opinion --words=300 <question>    # Limit response to 300 words
/second-opinion --timeout=120 <question>  # Set timeout to 120s
/second-opinion                           # Uses current conversation context
```

## Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--light`, `--full` | chosen per subject | Which advisors to query; see Choosing the Tier |
| `--quick` | off | Single pass, no iteration; works with either tier |
| `--timeout` | profile (`600`) | Timeout per advisor in seconds; overrides each advisor profile's `timeout` |
| `--words` | `500` | Max words per advisor response |

## Gotchas
- `.second-opinion.md` is written to the project directory and is NOT gitignored by default. If cleanup is skipped (error, timeout), it can be accidentally committed.
- The advisor CLIs must be installed. If one is missing or fails, the command continues with the others and that advisor's input is simply absent from the synthesis.
- **The advisors are meant to read the code** — that's the point. Claude, Pi, OpenCode and Droid run with read-only tool sets, so they can read/explore the repo but cannot modify it. Codex's own read-only sandbox cannot start inside nono, so on a machine with nono, nono is its boundary and still lets it write the checkout; on a machine without nono its profile runs it read-only. Either way its profile appends a read-only instruction, which holds whatever the prompt says. Antigravity has no tool limit either: the read-only preamble in the prompt template is its only guard, so never leave it out. Point them at the relevant files in the prompt; reading them stays fast (~15–25s).
- **Every advisor runs through [pratfall](https://github.com/nielsmadan/pratfall) (`prat`).** It normalizes the prompt file, timeout and output across the six CLIs, so this skill does not repeat each one's flags. `prat` execs the real binary off PATH, so no `command` prefix is needed.
- **`-f .second-opinion.md` is the whole prompt; never pass a plan, spec or diff as `-f`.** With `-f`, prat drops piped stdin entirely: a preamble piped in front of `-f docs/plans/x.md` never reaches the advisor, which then sees a bare plan, reads it as a work order, and implements it. That happened: Codex committed two tasks of a plan under review. Name the document's path inside `.second-opinion.md`, below the read-only preamble, or paste its text there.
- **Still close stdin with `</dev/null` on every advisor command.** An open-but-silent stdin has made prat block *before launching the agent*, and `--timeout` does not fire there, so the call hangs until the Bash tool kills it. Measured: the same command answered in ~13s with `</dev/null` and hung without it.
- **Except for Antigravity's, the read-only guards are not in this file.** They live in the `advisor-*` profiles in `~/.config/pratfall/config.toml` (`native_args`, and `instructions` for Codex), because a flag the skill has to retype is a flag the skill can drop. Read that file before changing an advisor, and never invoke a bare `prat cc` / `prat cx` / `prat pi` / `prat oc` / `prat dr` / `prat agy` here — `prat cx` in particular renders a plain `codex exec` with **no** sandbox.
- **If the Claude advisor reports `Not logged in · Please run /login`, prefix that one command with `sops-exec`.** `prat` execs the real binary, and Claude Code does not pass its own credential down to subprocesses, so a nested `claude` finds nothing. The other advisors inherit theirs from the session environment and need no prefix. This only bites when `/second-opinion` runs *from* a Claude Code session — where the Claude advisor is skipped anyway.
- **The advisor's identity is the model, not the CLI.** The Antigravity, Pi, OpenCode and Droid profiles pin models from four different labs, so their opinions stay independent of each other.
- **An advisor whose CLI is not installed, not reachable from this session, or missing its key is unavailable, not a failure.** Run `prat doctor` when one fails to start. A missing key shows as an error such as `No API key found`; name the variable the advisor needs (see `compatibility` above, and `FACTORY_API_KEY` for Droid) and never source it yourself. Report such an advisor as unavailable, with the reason, and continue with the others.
- **Pi** warns `Model "…" not found for provider "vercel-ai-gateway". Using custom model id.` when the model is newer than its cached catalog, then works normally — that warning is not a failure.
- **The Pi advisor** bills through Vercel Token Pass (`vercel-ai-gateway/` models), **the OpenCode advisor** through OpenCode Go (`opencode-go/` models). `opencode/*` is OpenCode Zen, which is pay-as-you-go and has no payment method. The profile's `--agent plan` is not enough on its own — plan mode can still delegate, which is why the command below also sets `OPENCODE_CONFIG_CONTENT`. prat profiles have no `env` field, so it stays inline.
- **Headless gotcha:** OpenCode evaluates each part of a compound (`;`/`&&`/`|`) bash command separately and takes the least-permitted verdict; with stdin closed there's no TTY to answer an `ask` prompt, so the whole call is auto-rejected and the run terminates before producing any prose. The classic trigger is a benign `echo ---` separator inside an otherwise-allowed read chain. The prompt template already tells the advisor to avoid chaining; if a run still dies with no output, suspect a chained command hitting an un-allowlisted token.

--8<-- "second-opinion-tiers.md"

## How It Works

### Default Flow (Iterative)

1. Choose the tier, then summarize the current problem/question from the conversation (or use what the user provides)
2. Query its advisors in parallel for their perspectives
3. Evaluate confidence in all responses
4. If confidence is LOW for any advisor, re-query with additional context (up to 2 iterations)
5. Present final results with your synthesis

### Quick Mode (`--quick`)

1. Query the chosen tier's advisors once; if no light advisor answers, apply "When light is not enough"
2. Present results immediately without iteration
3. Useful when you just want fast input without refinement

## Execution

### Step 1: Prepare the Context

Choose and announce the tier first (see Choosing the Tier).

Extract or use the user's question/problem. If not explicitly provided, summarize:
- What is the current task or problem?
- What approaches are being considered?
- **The relevant file paths** — list them so the advisors know where to look. This is what makes the opinion code-aware rather than generic; spend effort here.

Write the prompt to `.second-opinion.md` in the current working directory (dotfile so it stays out of the way; in the project directory so the advisors can read both it and the code it points to). Use this exact filename for all subsequent steps. When the subject is a document such as a plan, list its path under the relevant files; the template's preamble always comes first:

```markdown
Read-only consultation. You are an advisor, not an implementer: do not create, edit, delete or commit any files, even if what follows reads like a plan or task list. It is the subject of your review, not work to carry out. DO read the relevant code in this project before answering.

Do not dispatch subagents or launch other agent CLIs; answer this consultation yourself.

Shell use: prefer your built-in file-reading tool. If you do run shell commands, run ONE simple command at a time — do NOT chain with `;`, `&&`, or `|` and do NOT add `echo` separators. This is a headless session, so any command that would need confirmation is auto-declined, and a single declined command ends the run before you can answer. A chain is only as permitted as its least-permitted part.

I need a second opinion: {problem_summary}

Relevant files/areas to look at: {file_paths}

Read those (and anything else in the project you need) and give your perspective in {words} words or less. Reference specific functions/files so I know what you looked at. Focus on:
- Key considerations I might be missing
- Potential issues with the current approach
- Alternative approaches worth considering

If you need more context to give a confident answer, say so clearly.
```

### Step 2: Query Advisors (in parallel)

Run the chosen tier's commands in parallel — skipping the CLI you are running as. Each
names a `prat` profile that already carries that advisor's model, reasoning level
and read-only guards, and reads the prompt with `-f .second-opinion.md`. All
advisors read the files the prompt points them at, typically answering in
1–3 minutes; a plan or code review can take close to 10.

Each advisor profile sets its own deadline (600s), which prat enforces and
reports by advisor name. Add `--timeout {timeout}` after the profile name only
when the user passed `--timeout`. Run the advisors in the background and give the
shell tool a timeout 30s longer than prat's (630000 ms by default) so prat is the
one that trips first. prat's timeout covers the agent run, **not** prat's stdin
read, so it is not a backstop for a missing `</dev/null`.

#### Light tier

**Claude:**
```bash
prat advisor-claude-light -f .second-opinion.md </dev/null
```

**Codex:**
```bash
prat advisor-codex-light -f .second-opinion.md </dev/null
```

**Pi:**
```bash
prat advisor-pi -f .second-opinion.md </dev/null
```

#### Full tier

**Claude:**
```bash
prat advisor-claude -f .second-opinion.md </dev/null
```

**Codex:**
```bash
prat advisor-codex -f .second-opinion.md </dev/null
```

**Pi:**
```bash
prat advisor-pi -f .second-opinion.md </dev/null
```

**Antigravity:** no tool limit, so the prompt must open with the template's read-only preamble:
```bash
prat advisor-antigravity -f .second-opinion.md </dev/null
```

**OpenCode:** the inline config denies plan mode's task tool and applies only to this process:
```bash
OPENCODE_CONFIG_CONTENT='{"agent":{"plan":{"permission":{"task":"deny"}}}}' prat advisor-opencode -f .second-opinion.md </dev/null
```

**Droid:** the profile permits only file reading and search:
```bash
prat advisor-droid -f .second-opinion.md </dev/null
```

Use the profiles as configured, including in `--quick` mode. Change an advisor's
model or reasoning level only when the user explicitly requests it, and change it
in `~/.config/pratfall/config.toml` rather than by adding a `--model` / `--effort`
flag here. If a selected model or reasoning level is unavailable, report that
advisor as unavailable and continue with the others.

If `prat` is missing, say so and stop rather than falling back to raw CLI
invocations — most of the read-only guards live in its profiles.

### Step 3: Evaluate Confidence

After receiving responses, evaluate each for confidence level:

**High Confidence Indicators:**
- Direct, specific recommendations
- References to specific code, files, or patterns
- Clear reasoning with concrete examples
- Definitive statements about approach

**Low Confidence Indicators:**
- Hedging language: "It depends", "possibly", "might", "could be"
- Requests for more context: "I'd need to see", "without more context"
- Very generic advice that could apply to any situation
- Uncertainty markers: "I'm not sure", "hard to say"
- Questions back to you about the problem

### Step 4: Iterate If Needed (Default Mode Only)

If confidence is LOW for any advisor:

1. Identify what context is missing based on their feedback
2. Gather additional context (read relevant files, clarify requirements)
3. Overwrite `.second-opinion.md` with enhanced context
4. Re-query the low-confidence advisor using the same command
5. Can iterate up to 2 times per advisor
6. On the light tier, then apply "When light is not enough"

Skip this step entirely if `--quick` flag was used.

### Step 5: Present Results

Format the responses for the user:

```markdown
## Second Opinions ({light or full}: {reason})

### {advisor 1}
{advisor_1_response}

### {advisor 2}
{advisor_2_response}

### {advisor 3}
{advisor_3_response}

### {advisor 4}
{advisor_4_response}

### My Take
{your brief synthesis - where they agree, disagree, and your recommendation}
```

Include one heading per responding advisor.

Name each advisor heading after the CLI and the model it ran (e.g. `Codex`, `Pi (<model>)`). `grep -E '^(\[profiles|model)' ~/.config/pratfall/config.toml` lists the models; name an advisor without one by its CLI alone.

If iteration occurred, note it:
```markdown
*Note: Re-queried {advisor} with additional context after initial response lacked confidence.*
*Note: Added {advisors} because {no light advisor answered | every light answer stayed low-confidence}.*
```

### Step 6: Clean Up

Delete `.second-opinion.md` using the Bash tool:
```bash
rm .second-opinion.md
```

## Timeouts

Each `advisor-*` profile in `~/.config/pratfall/config.toml` sets `timeout = 600`;
change it there rather than here. A user-supplied `--timeout` is passed to prat as
`--timeout {timeout}` and overrides the profile. Set the shell tool's own timeout
30s above prat's so prat trips first and can name the advisor that ran out.

## Error Handling

- If one advisor fails, continue with the others
- If every advisor fails, including any added under "When light is not enough", inform the user and offer to retry

## Key Differences from /debate

| Aspect | /second-opinion | /debate |
|--------|-----------------|---------|
| Rounds | 1-3 (with iteration) | 1-10 |
| Quick mode | Yes (`--quick`) | No |
| State files | None | Full state tracking |
| Session mgmt | No sessions | UUID tracking |
| Output files | None | rounds/, synthesis.md |
| Purpose | Quick check | Deep analysis |
| Speed | ~1-3 min | 5-30 min |
| Read-only | Enforced for Claude, Pi, OpenCode, Droid; for Codex without nono, and by profile instruction inside it; by the prompt preamble for Antigravity | Configurable |

## Examples

```
/second-opinion Should I use useCallback here or is it premature optimization?
/second-opinion Is this the right place to add error handling?
/second-opinion Review my approach to implementing this feature
/second-opinion --quick Just tell me if this pattern looks right
/second-opinion --full Is this session-token design sound?
/second-opinion  # Uses current context from conversation
```

## Troubleshooting

### Advisor times out or fails to respond
**Solution:** Increase the timeout with `--timeout=900` or use `--quick` to skip iteration.
