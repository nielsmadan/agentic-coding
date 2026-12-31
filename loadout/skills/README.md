# Skills

Skills extend Claude Code with specialized workflows and capabilities. Invoke them with `/<skill-name>` followed by any arguments.

This file is for humans. Agents get each skill's `description:` frontmatter
injected automatically, so neither `AGENTS.md` nor `CLAUDE.md` restates the
catalog — keep the good trigger wording in the frontmatter, not here.

## Full list

| Skill | Purpose |
|-------|---------|
| `/approaches` | Work out how to solve a defined problem — a `blind-spots` interview (a problem map when stuck; none on a follow-up), prior art plus 5-8 structurally different approaches, one relaxing a hard constraint, cut to the credible few, one independent critic subagent per survivor, then a recommendation with trade-offs; hands off to `chipshot`/`longshot` only for implementation work (`--debate` adds `second-opinion` advisors). `longshot` embeds it on a real approach fork; `chipshot` offers it on a close call |
| `/blind-spots` | Surface consequential decisions a plan, design, or research brief left silently assumed — read existing context, then ask in dependency order with recommendations. Returns a settled brief to a calling workflow without adding a closing confirmation; unknown facts remain research tasks |
| `/callboard` | Message other agent sessions on this machine — direct chat, group chat, mail with attachments — through the callboard CLI, which rings the recipient through bellhop. Vendored from the callboard package |
| `/check-agent-logs` | Search Claude Code, Codex, Cursor CLI, Devin CLI, Droid, and Pi session logs with the `slimetrail` CLI to recover prior context across the current project and sibling checkouts (all agents by default; `--agent` narrows to some or the `current` one); `slimetrail timeline` lists when sessions were active in a date range |
| `/check-notes` | Find information in the user's personal Obsidian vault at `~/wrksp/notes` — reads its hand-maintained `index.md` map to locate the topic, falls back to searching the vault |
| `/code-review` | Cleans comments and mechanical loose ends automatically, then reviews code. Comprehensive mode runs 10 language-agnostic aspects plus applicable add-ons; `--quick` uses one integrated reviewer |
| `/codebase-review` | Whole-codebase review programme — recon and system overview, a `blind-spots` interview, `review-plan` and plan approval, then aspect by aspect (state, API, startup, auth, tests, security, feature deep dives, …) a doc plus verified findings into one ledger/TODO, closed by a consistency sweep, consolidation, hotspots and an architecture roadmap. By default walks the plan with you one aspect at a time: you confirm a table of policy rulings and decide judgment calls item by item; `--auto` runs independently after the gate, with end-of-run decision waves for major changes. `--fix` hands settled findings to a `crew` of worker sessions in worktrees or sibling clones, integrated locally by fast-forward; reports user-facing and other changes. Resumable |
| `/colima` | Diagnose Docker in the Colima VM — a stopped VM, the sandboxed-session limits, and Colima reporting `Running` over a dead daemon |
| `/crew` | Several sessions on one piece of work, linked by a callboard group chat and brief files: a lead that works with you and briefs implementers (default), or peers that claim aspects as equals while one host integrates (`--mode peers`). Members are worktrees, sibling clones, or a dependency's checkout in another repo that the lead tests against through a local override (`--dependency`). Integration is local fast-forward only, never a push: `crew integrate dev2` lands a worker's commits and brings the other idle checkouts level. Bundles `scripts/crew.py` (init, add, join, sync, integrate, status); used by `codebase-review --fix` and `release-review` |
| `/commit` | Commit only the changes THIS session made (never another agent's work in a shared checkout) — stages by explicit path, hunk-level when a file is co-edited. With a message arg, one commit; with no arg, splits the session's work into the fewest self-contained commits (a feature plus its tests, docs and connected chores stay together) and auto-writes each feat/fix/chore message |
| `/debug-log` | Add debug logging to trace code execution |
| `design-review` (project kit) | Standalone visual design and usability review for desktop, mobile, and web screens or flows (`--ui`, `--ux`); available through the web, mobile, and desktop kits |
| `design-workbench` (project kit) | Set up a Storybook screen/component catalog, explore UI changes, refresh coverage, and find commit-linked design previews (`setup`, `explore`, `refresh`, `history`); available through the web, mobile, and desktop kits |
| `/deslop` | Copy-edit text to strip AI/LLM writing tells (overused words, significance-inflation phrases, scene-setting openers, em-dash overuse, rule-of-three, "it's not X, it's Y"); `--report` to flag without rewriting |
| `/doc` | Documentation: assess gaps/staleness/quality/cleanup, preserve useful knowledge and remove extra files; or explicit review/update/generate/session (--review, --update, --generate, --session) |
| `/evaluate-tech` | Structured adoption decision for a library, tool, or hosted service — uses blind-spots when consequential choices remain open, triages hard vs. soft constraints, enumerates 5-8 candidates, then scores each against one rubric with maintenance health as a mandatory gate |
| `/explain` | Generate project explanation docs in `docs/explain/`, or explain a diff in the conversation (`--diff`, `--architecture`, `--flows`, `--syntax`, `--system`, `--infra`, `--test`, `--all`, `--staged`, optional topic filter) |
| `/guide` | Walk through a multi-step UI/console task (e.g. cloud permission setup), re-printing a live step tracker at the bottom of every reply so you never scroll up |
| `/hard-fix` | Escalation workflow for stubborn bugs |
| `/huh` | Explain the previous assistant reply, or supplied text, in more detail with selectively relevant context |
| `/ideation` | Generate ideas with structure when stumped — on what to build, the real problem, or a solution. Routes frameworks by stuck-state, diverges then converges to a prioritized shortlist (`--problem`, `--feature`, `--solution`, `--quick`) |
| `/intake` | Turn an idea into a Cadet task with a spec — looks for an existing task or tool, runs only the check it needs (`ideation`, `blind-spots`, `approaches` or a design skill), shows the task, then saves it as ready or only noted. Builds nothing |
| `/improve-agent-instructions` | Audit and improve the always-loaded instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) — scores gotcha density, derivable/duplicated content, progressive disclosure, and conflicting rules; proposes removals as well as additions |
| `/library-docs` | Generate/refresh a per-repo `library-use` reference — official docs + changelog links, pinned versions, and distilled correct-usage conventions for the repo's fast-moving/niche libraries. Re-run version-checks entries: same-API bumps auto-update, API-changing bumps report + draft a migration and ask before applying |
| `/longshot` | Long autonomous build session from a brief — informed recon, a `blind-spots` interview, mandatory `review-plan`, and a task-specific readiness check before final approval. After approval, autonomous execution with per-task implementer/reviewer/fixer subagents on explicitly chosen models, an on-disk rulings ledger, a whole-branch review, the plan harvested into docs and deleted, the run's commits squashed, and a handoff report (`--plan`, `--no-worktree`) |
| `/pdf` | PDF processing: read, merge, split, create, fill forms, OCR |
| `/perf-test` | Set up and run performance tests; preserve occasional manual procedures and results in `docs/tests/` |
| `/chipshot` | Lightweight middle-tier planning — the session (on Opus or stronger) or a read-only Opus subagent drafts a concrete plan (approach, file manifest, ordered steps, risks, open questions). The session verifies prerequisites before one go-ahead gate, then implements in auto mode, runs `qa --fix` and one mandatory `code-review --multi`, fixes all valid findings, verifies, repeats QA only after substantial code changes, and updates canonical docs. Never enters plan mode (dodges the plan-mode permission prompts). `--review` runs multi-agent `review-plan` before the gate. `--plan-only` saves the plan to `docs/plans/<YYYY-MM-DD>-<task-slug>.md` (or a requested path) and stops; combines with `--review`. `--complete` skips planning for work already done ad hoc in the session and runs only the finishing steps (QA, review, docs, commit, squash) |
| `/pre-existing` | Force a rigorous investigation of "pre-existing" test/lint/type/CI failures instead of dismissing them |
| `/qa` | QA the last developed feature or a specified target: enumerate paths and edge/error/loading states, exercise the real browser/device/CLI/plugin/API, and report evidence and coverage; `--fix` repairs confirmed bugs and retests |
| `/qa-tour` | Prepare staged and unstaged changes or a specified scope/target, then use guide for a short walkthrough the user clicks through; covers the main workflow without exhaustive QA |
| `/read-docs` | Search internal project documentation (proactive) |
| `/release-review` | Whole-product pre-release review programme — product map and target flows, cross-cutting conventions, then command by command with the user, deriving principles from individual decisions and grouping clear recommendations for approval in the changes ledger; hands ready batches to parallel implementer sessions, then sequences code review, docs, QA and release, and harvests it all into `docs/`. Resumable |
| `/research-general` | Research a non-technical topic online (academic, news, primary sources, consumer, fact-checks) using parallel agents; uses blind-spots first when an unresolved decision would change the investigation |
| `/research-tech` | Research technical/developer topics using parallel agents — libraries, errors, comparisons, capabilities, ecosystem signal; uses blind-spots first when an unresolved decision would change the investigation |
| `/resolve-conflicts` | Git merge conflict resolution |
| `/review-architecture` | System architecture review — layering, module boundaries, coupling, pattern fit, quality attributes (--staged, --all, --multi) |
| `/review-cleancode` | Clean code principles review — SOLID, DRY, YAGNI, KISS, code smells (--staged, --all, --multi) |
| `/review-comments` | Review comments for necessity, accuracy, duplication, clarity, and concision (--all, --staged, --changed) |
| `/review-consistency` | Consistency review — checks that a change follows the codebase's existing patterns (naming, placement, mechanisms, sibling shape, registration), citing the precedent for each divergence (--staged, --all) |
| `/review-correctness` | Correctness review — logic, state transitions, races, exhaustiveness, unknown external values, error handling, deadlines, cancellation, and retry safety (--staged, --all) |
| `/review-functional` | Pragmatic functional review — effects at the edges, no hidden shared state, no mutation of a caller's data, determinism (--staged, --all). Excludes currying, recursion and monads by design |
| `/review-history` | Analyze git history and past issue logs |
| `/review-interfaces` | Interface design review for functions, classes, components (--staged, --all) |
| `/review-library-use` | Reviews code against the repo's `library-use` conventions — stale/renamed APIs, deprecated patterns, missing required setup a general reviewer misses. Auto-invoked by `code-review` when a `library-use` reference exists |
| `/review-logs` | Analyze session transcripts for failure patterns and suggest fixes |
| `/review-perf` | Performance analysis (--staged, --all) |
| `/review-plan` | Multi-agent review of implementation plans |
| `/review-product` | Review a product from the user's perspective — build a persona, map use cases, audit friction/gaps (`--live`, `--multi`); writes to `docs/product/`, checks it against `docs/prd/` |
| `/review-security` | Quick security review of a change or a few files (--staged, --all) |
| `/security-audit` | Cloudflare's full security audit, vendored unmodified by `bin/vendor-security-audit`: unit review with second checks and cross-unit passes, diff review against its baseline, threat model drafts |
| `review-swiftui` (project kit) | SwiftUI presentation, accessibility, adaptive layout, navigation, localization, keyboard focus, and macOS window commands; bundled with `review-swift` in the `swiftui` and `macos` kits |
| `/review-tidy` | Coordinate comment cleanup through `review-comments` and fix the mechanical loose ends a change leaves behind — docs naming renamed or removed symbols, orphaned private code, stale test names, formatter and lint autofixes (--staged, --all, --fix). Runs as a `code-review` preflight |
| `/review-todo` | Turns a completed review into a persistent workflow: proposes the complete ordered plan for approval, then implements accepted findings and commits them in logical chunks |
| `/second-opinion` | Get a second opinion |
| `/skill-creator` | Guide for creating skills |
| `/squash-commits` | Squash unpushed commits into clean higher-level feat/fix/chore commits per the commit policy (`--conservative`, optional base ref) |
| `/status` | Report changed files, the last session task and whether it is present or committed, code-review coverage, active task-list progress, open work, and the recommended next task |
| `/temp` | Make temporary code changes for testing, easily undone with `/temp undo` |
| `/test` | Tests: assess state and run the right action (default, no args — runs the suite, then routes failures to fix, gaps to generate, smells to review, and bloat to thin), or explicit review/generate/thin (`--review`, `--generate`, `--thin`) |
| `/web-fetch` | Fetch escalation ladder (`jina-fetch`, `--proxy`, the logged-in `agent-chromium` browser), failure signatures, verbatim quotes from the cached page, and per-host routes (Reddit, Stack Overflow, shops) |

## Detailed usage

### /code-review

Clean up comments and mechanical loose ends automatically (via `review-tidy --fix`, which invokes `review-comments --fix` and formats last), then review code with optional multi-model feedback. The cleanup is reported separately instead of being scored as a review finding. Safe fixes from the reviewers themselves are applied too and listed under "Applied automatically": ones that cannot change production behaviour, with any change to what a test executes verified by running the tests first.

**Arguments:**
- `<target>` - File, directory, or PR to review
- `--quick` - One integrated review pass with no independent scorer-agent round; cannot combine with aspect flags or `--multi`
- `--functional` - Review functional principles only; included in the default comprehensive fan-out
- `--consistency` - Review consistency with existing codebase patterns only; included in the default comprehensive fan-out
- `--defensive` - Review defensive-programming gaps only; included in the default comprehensive fan-out
- `--multi` - Also get external reviews through `/second-opinion`; add `--light` or `--full` to set its tier
- `--fix` - Skip the fix-scope prompt and fix everything (Critical, Should Fix and Nice to Have), declining with a reason any finding whose premise fails or that needs the user's decision. With `--re`, re-reviews the fixes once
- `--readonly` - Change no file: the cleanup only reports, nothing is auto-applied, and the run ends with draft PR comments for the author instead of a fix prompt. For other people's PRs

**Examples:** `/code-review --quick`, `/code-review src/api/ --multi`, `/code-review --fix --re`, `/code-review 123 --readonly`

Ends with a selectable fix-scope prompt (Critical only / Critical + Should Fix / everything incl. Nice to Have / don't fix) whenever the review found anything actionable, except under `--readonly` and `--fix`.

---

### /review-todo

Explicit invocation only, intended for large reviews spanning multiple areas. Ordinary requests to fix review findings do not activate it or create a state file.

Turns the most recent completed review into `.review-todo.md`, inspects every finding, and immediately presents the complete proposed disposition and ordered implementation plan. Decisions, implementation approaches, verification, and commit results stay in the file so the workflow can resume after context loss.

No implementation starts until you approve the whole current plan. Requested changes are folded into the state file and the complete revised plan is presented again. After approval, accepted fixes are verified and committed in the fewest self-contained chunks; the temporary state file is never committed and is removed after successful completion.

**Arguments:**
- `fix <ids>` - Request proposed fixes for specific findings
- `ignore <ids>` - Request proposed ignores for specific findings
- `resume` - Continue the active `.review-todo.md` workflow
- `go` - Approve the complete current plan and begin implementation

**Examples:** `/review-todo`, `/review-todo fix 2,3,9; ignore 7`, `/review-todo resume`, `/review-todo go`

---

### /debug-log

Add debug logging statements to trace code execution. Supports any language (JS/TS, Python, Go, etc).

**Arguments:**
- `<topic or area to debug>` - What to instrument with logging

**Example:** `/debug-log authentication flow`

---

### /doc

Assess, review, update, generate, and prune documentation, or capture durable session knowledge.
Cleanup extracts useful knowledge into the defined doc set, repairs links, and removes the
superseded files as part of the approved plan.

**Arguments:**
- No arguments - Assess gaps, staleness, quality, and cleanup; propose an action plan
- `--review` - Check existing docs against standards
- `--update` - Sync affected living docs to code
- `--generate <target>` - Create docs for specified code
- `--session [--md <file>]` - Capture the current conversation or a supplied transcript,
  including occasional manual test procedures and dated results in `docs/tests/`
- `--staged` - Scope to git staged files
- `--unpushed` - Scope to files changed across all unpushed commits
- `--all` - Scope to entire codebase

**Examples:**
- `/doc --review --staged`
- `/doc --generate src/utils/parser.ts`
- `doc --session` after an occasional restore drill or performance experiment

`docs/tests/<name>/README.md` holds the repeatable procedure; `runs/` holds historical results.
Only operations whose results a later run compares against get records. Routine automated
suite runs and ordinary feature QA passes do not, even when launched by hand.

---

### /evaluate-tech

Structured adoption decision for a library, tool, or hosted service. Enforces the two things ad-hoc evaluation skips: maintenance health checked for every candidate upfront (so a recommendation never flips once someone thinks to ask), and hard-vs-soft constraint triage — current architecture becomes an integration-cost line, never a silent filter on the candidate pool.

Enumerates 5-8 candidates wide (including the platform primitive, build-it-yourself, and do-nothing), hard-filters, then evaluates each in a parallel sub-agent against one identical rubric. Picks a criteria profile: Library (bundle size, module format, types, peer deps), Tool (install footprint, platform coverage, CI, upgrade history), or Service (pricing at 10x, export completeness, SLA, vendor durability). Reports a comparison matrix in-conversation; writes no files.

Maintenance health is judged on substance, not cadence: bot-vs-human commit split, whether maintainers still answer issues, whether community fixes land, and whether the current major is quietly in maintenance-only mode behind a v-next branch.

For learning how to use something already chosen, or open-ended research, use `/research-tech`.

**Arguments:**
- `<what you need>` — optionally `| candidate, candidate, ...` to seed the list

**Examples:**
- `/evaluate-tech date formatting for our React web app`
- `/evaluate-tech error tracking service | Sentry, Bugsnag, Rollbar`
- `/evaluate-tech linter to replace ESLint`
- `/evaluate-tech is react-native-keychain still worth adopting`

---

### /explain

Generate aspect-based project explanations. `--diff` instead explains a code change directly in the conversation and writes no files.

**Arguments:**
- `--diff [target]` - Explain current changes, a commit/range/branch, or a PR in the conversation without writing files
- `--architecture`, `--flows`, `--syntax`, `--system`, `--infra`, `--test` - Generate the selected aspect document(s)
- `--all` - Generate all six aspect documents
- `--staged` - Scope an aspect or `--diff` to staged files
- `--unpushed` - Scope an aspect or `--diff` to unpushed commits
- `[topic]` - Narrow an aspect to a topic such as `database` or `login`

**Examples:**
- `/explain --diff`
- `/explain --diff --staged`
- `/explain --diff 123`
- `/explain --architecture database`
- `/explain --all`

---

### /hard-fix

Escalation workflow for stubborn bugs. Combines parallel investigation using research-tech, debug-log, review-history, and second-opinion.

**Arguments:**
- `<description of the persistent problem>`

**Example:** `/hard-fix login fails intermittently on iOS`

---

### /pre-existing

Force a thorough investigation of "pre-existing" test, lint, type, build, or CI failures instead of dismissing them. Replaces the old `block-test-dismissal` Stop hook.

**Arguments:**
- `[optional: name of the failing check, file, or error]`

**Example:** `/pre-existing tsc errors in src/api`

---

### /perf-test

Set up and run performance tests (profiling, load testing, or E2E scenarios). Includes improvement cycle to implement fixes and compare results.

Occasional manual runs save their procedure and dated results under `docs/tests/<name>/`,
using `doc`'s shared convention. Saving a completed run uses `doc --session` without rerunning it.

**Arguments:**
- `<target>` - File, function, endpoint, or service to test

**Example:** `/perf-test /api/checkout`

---

### /review-plan

Multi-agent review of implementation plans before execution. Spawns parallel agents for external opinions, alternative solutions, and adversarial critique.

**Arguments:**
- `[path to plan file]` - Optional, uses current plan context if omitted

**Example:** `/review-plan`

---

### /qa

Exercise the last developed feature through its real interface. Enumerate paths,
edge cases, and loading/error/recovery states before running them. Reports the
coverage matrix, reproducible findings, and evidence in the conversation; it writes a
`docs/tests/` record only when asked, or when the run produced measurements or a setup
a later run would refer back to.

**Arguments:**
- No arguments - Infer the last developed feature from the conversation and relevant changes
- `[target or scope]` - Select a feature, URL, app, command, plugin, or API workflow
- `--fix` - Repair confirmed bugs and rerun affected paths; default is report-only

**Examples:**
- `/qa`
- `/qa password reset, including expired links`
- `/qa the export command`
- `/qa plugin resume behavior --fix`

---

### /qa-tour

Prepare the correct build and sample data, open the feature's starting screen, then
use `/guide` to walk you through the main workflow. You perform the feature actions;
the agent handles setup, observes progress, and helps when something differs.
Skips exhaustive edge cases and forced loading/error states.
Changes requested or reported during the tour trigger a fresh UI check and updates
to all affected remaining instructions, preserving your place in the walkthrough.

**Arguments:**
- No arguments / `--changed` - Staged and unstaged changes, including untracked files; with no arguments and a clean tree, unpushed commits
- `--staged` / `--unstaged` - Only that set of changes; unstaged includes untracked files
- `--unpushed` - Changes across unpushed commits
- `--all` - A short representative workflow from the whole project
- `[target]` - Select a feature, URL, app, or consumer workflow; with a flag, narrow that scope

Empty scopes stop without falling back to pushed commits.

**Examples:** `/qa-tour`, `/qa-tour --staged`, `/qa-tour --unpushed`, `/qa-tour saved filters`

---

### /read-docs

Search and read internal project documentation (docs/, README.md, CLAUDE.md).

**Arguments:**
- `<keywords or topic>`

**Example:** `/read-docs authentication patterns`

---

### /research-tech

Research a programming topic online using parallel agents. Searches documentation, GitHub issues, and general solutions.

**Arguments:**
- `<topic or error message>`

**Example:** `/research-tech React 19 use() hook`

---

### /research-general

Research a non-programming topic online using parallel agents. Searches Wikipedia, academic papers (arxiv/SSRN), established news outlets, primary government/organizational sources, and forums.

**Arguments:**
- `<question, topic, or claim to verify>`

**Examples:**
- `/research-general what does the evidence say about screen time and adolescent sleep`
- `/research-general "humans only use 10% of their brain"`
- `/research-general nuclear vs solar economics for grid power`

---

### /resolve-conflicts

Resolve git conflicts from any operation (merge, rebase, cherry-pick, stash, revert). Detects conflict type and provides correct continuation commands.

**Arguments:**
- `[file path]` - Optional, resolves all conflicts if omitted

**Example:** `/resolve-conflicts src/index.ts`

---

### /review-comments

Review comments in full-file context. Finds repeated rationale, stale or vague explanations, verbose "why" comments, code narration, and comments better replaced by naming or structure. Reports file coverage and uses parallel batches for large scopes.

**Arguments:**
- `--all` - Entire maintained source tree
- `--staged` - Git staged files
- `--unpushed` - Files changed since the upstream merge base
- `--changed` - Git unstaged changes
- `<target...>` - One or more source files or directories
- `--fix` - Apply safe comment-only removals and rewrites
- `--report` - Report findings only, without prompting or editing
- Default: `--staged --changed` combined; when both are empty, unpushed commits

**Example:** `/review-comments --staged`

---

### /review-consistency

Check that a change does things the way the codebase already does them. For each added or changed construct it finds existing siblings of the same kind and flags divergences in naming, placement, mechanisms (errors, logging, config, existing helpers), sibling shape, and registration — every finding cites at least two agreeing precedents or a written rule. Documented project rules and the newer of two competing patterns win over older precedent. `--all` reports clusters where the codebase itself has competing patterns. Findings safe to apply without a decision are tagged `autofix` — private renames, names-only doc list entries, test code moved unchanged to where siblings keep it, ad-hoc test mocks replaced by the established fixture — and `code-review` applies them after verifying test changes. `code-review --consistency` selects this reviewer.

**Arguments:**
- `--staged` - Git staged files
- `--unpushed` - Files changed across all unpushed commits
- `--changed` - Git unstaged changes
- `--all` - Entire codebase (competing-pattern audit)
- Default: files from the current conversation context

**Example:** `/review-consistency --staged`

---

### /review-correctness

Review normal behavior and state transitions, then failure paths and changing assumptions. Covers ordinary bugs, races, exhaustiveness, external unknowns, misleading defaults, deadlines, cancellation, and retry safety. `code-review --correctness` selects this reviewer; `--logic` and `--defensive` are aliases selecting the same reviewer once.

**Arguments:**
- `--staged` - Git staged files
- `--unpushed` - Files changed across all unpushed commits
- `--changed` - Git unstaged changes
- `--all` - Entire codebase
- Explicit file or directory target, otherwise files from the current conversation context

**Example:** `/review-correctness --staged`

---

### /review-functional

Review code against pragmatic functional principles: effects pushed to the edges, no hidden shared state, no mutation of a caller's data, deterministic functions, declarative transforms. Deliberately non-dogmatic — currying, point-free style, recursion and monads are out of scope and never reported as findings.

**Arguments:**
- `--staged` - Git staged files
- `--unpushed` - Files changed across all unpushed commits
- `--changed` - Git unstaged changes
- `--all` - Entire codebase (uses parallel agents)
- Default: files from the current conversation context

**Example:** `/review-functional --staged`

---

### /review-history

Analyze how code changed over time using git history and past issue logs. Useful for investigating regressions.

**Arguments:**
- `<file, function, or feature area>`

**Example:** `/review-history src/auth/login.ts`

---

### /review-logs

Analyze Claude Code session transcripts for failure patterns (retry loops, permission denials, command failures) and suggest concrete fixes.

**Arguments:**
- `--days N` - Lookback window (default: 14)
- `--project <name>` - Filter to a specific project
- `--verbose` - Include problematic session IDs for manual review

**Examples:**
- `/review-logs`
- `/review-logs --days 30 --project my-app`

---

### /review-perf

Static performance analysis for algorithmic complexity, memory leaks, N+1 queries, and render issues.

**Arguments:**
- `--staged` - Git staged files (default)
- `--unpushed` - Files changed across all unpushed commits
- `--all` - Entire codebase

**Example:** `/review-perf --staged`

---

### /review-security

Quick security review for vulnerabilities, secrets, and unsafe patterns. Checks OWASP Top 10, hardcoded secrets, and dependency vulnerabilities. For a full codebase audit, use `/security-audit`.

**Arguments:**
- `--staged` - Git staged files (default)
- `--unpushed` - Files changed across all unpushed commits
- `--all` - Entire codebase

**Example:** `/review-security --all`

---

### /review-tidy

Fix what a change left stale: docs, examples, config and help text that name a symbol, flag or path the diff renamed or removed; unexported code the diff orphaned; test names that name a renamed symbol; and the project's own formatter and lint autofixes. First invokes `review-comments` for comment cleanup, then applies mechanical fixes with one right answer and no behaviour change; other findings are reported for a decision. Formatting runs once after all cleanup edits. `code-review` invokes this skill with `--fix`.

**Arguments:**
- `--staged` - Git staged files
- `--unpushed` - Files changed across all unpushed commits
- `--changed` - Git unstaged changes
- `--all` - Entire codebase (comments, orphans, doc paths and formatter; no diff to compare)
- `<target...>` - One or more files or directories
- `--fix` - Apply safe comment cleanup and every mechanical fix without prompting
- `--report` - Report what would be fixed without prompting or editing; formatters run in check mode only
- Default: `--staged --changed` combined; when both are empty, unpushed commits

**Example:** `/review-tidy --staged --fix`

---

### /second-opinion

Get input from independent advisors on the current problem or question — of Claude,
Codex, Antigravity, Pi, OpenCode and Droid, the CLIs the session is not running as.
Simple, low-risk subjects get a light tier (Claude, Codex and Pi, the first two on
cheaper settings), and the rest get every advisor. Subjects such as authentication,
payments and data migrations always get the full tier.

**Arguments:**
- `--light` / `--full` - Set the tier instead of letting the skill choose
- `--quick` - Single pass, no iteration
- `--timeout=<seconds>` - Timeout per advisor (default: each advisor profile's `600`)
- `--words=<n>` - Max words per advisor response (default `500`)

**Example:** `/second-opinion --quick`

---

### /skill-creator

Guide for creating effective skills. Use when creating or updating skills.

**Example:** `/skill-creator`

---

### /test

Assess test state, review test quality, generate lean tests, or thin an area into small unit tests plus a few boundary tests.

**Arguments:**
- No arguments - Assess test state (run suite, survey failures, gaps, quality, and bloat), propose an action plan, and run selected items (default)
- `--review [target]` - Check test quality against the testing principles
- `--generate <target>` - Create tests for specified code
- `--thin [target]` - Cut upkeep and run time, one area at a time: move logic checks into unit tests, shorten waits, and show which valueless or redundant tests can be removed safely
- `--staged` - Scope to git staged files
- `--unpushed` - Scope to files changed across all unpushed commits
- `--changed` - Scope to unstaged files
- `--all` - Scope to entire codebase

**Examples:**
- `/test`
- `/test --review --staged`
- `/test --generate src/utils/parser.ts`
- `/test --thin tests/`
