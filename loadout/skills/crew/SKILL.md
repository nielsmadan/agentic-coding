---
name: crew
description: Run several agent sessions on one piece of work, connected by a callboard group chat and brief files, with every change integrated locally by fast-forward and nothing pushed. A lead that works with the user and briefs implementers (default), or peers that claim aspects as equals while one host integrates; members can be worktrees, sibling clones, or a checkout of a dependency in another repo that the lead tests against locally. Covers setup, joining, briefs, the worker loop, integration, and syncing every other checkout without a push. Use when the user says "crew", "set up workers", "one session reviews, another implements", "hand this to dev2", "work on this as equals", "have someone change the dependency", "join the crew", "crew join", "integrate dev2", "bring my other checkouts up to date", "sync dev1 into dev2 without pushing"; also the hand-off layer for codebase-review --fix and release-review. Not for subagents inside one session, or for a single-session build (chipshot, longshot).
argument-hint: '[join [LEAD] | status | sync | NAME... to set up workers]'
---

# Crew

One **lead** session talks with the user, decides what gets built, writes briefs and integrates.
One or more **workers** each implement briefs in their own checkout and report back. The git
side runs through `scripts/crew.py` in this skill's directory; call it by absolute path, written
`crew` below:

```
python3 <this skill's directory>/scripts/crew.py <command>
```

Briefs and reports use the formats in `references/brief.md`. Messages go through callboard, in
one open group per crew, the **crew chat**.

--8<-- "crew-shapes-rules.md"

## Messaging: the crew chat

Every member talks through callboard; its skill has the commands. The lead creates an open group
for the crew, members join it, and briefs, reports, hellos and blockers are posted there.

- **Handles.** A session's handle is the starred row of `callboard who`. A session with none joins
  under the default handle the global instructions define (`callboard2` for `callboard/dev2`). The
  lead's handle is what `crew init --session` records.
- **Send** `<line>` to a member, everywhere below, means posting it in the chat with an @mention
  of that member: `callboard group send <chat> "@<handle> <line>"`. Only an @mention rings: a post
  wakes only the members it names, and everything else waits unread until the next
  `callboard read group:<chat>`. Every question mentions whoever must answer it.
- **Announce** `<line>` means posting it in the chat without a mention.
- **Paths, not documents.** Send `brief <absolute path>`, never the brief itself.
- **Manual relay** when a session cannot be reached: `callboard join` says bellhop does not know the
  session (it was started outside the launcher). Print the line for the user instead, `tell <worker>: brief <path>` or
  `tell <lead>: report <path>`, and say so at setup, since it costs the user a step per batch.

A name such as `fr2` is a session name, not a directory name. Resolve its checkout before
registering a worker; never substitute a guessed sibling such as `../dev2`. If the checkout cannot
be established, ask for the path before changing crew state.

## Lead: setup

1. **Check that you can be reached.** Run `callboard who`, and join if no row is starred. If
   `join` says bellhop does not know this session, or your starred row's route is `-`, stop and
   tell the user to restart this session through the launcher: every report would otherwise fail
   to reach you.
2. **Initialise** in the lead's checkout, on the integration branch:
   `crew init --session <your handle> --chat crew-<project> [--mode peers]`, where `<project>` is the
   project name the global instructions define (the repository's name). Then open the chat:
   `callboard group create crew-<project> --open --project <project>`. If that name is taken by
   another crew, add a suffix and run `crew init --chat` again with it.
3. **Run the check command on `I`** and post the baseline in the chat:
   `baseline <sha>: <command> → <summary line>, exit <code>`. Workers level with that tip reuse it.
--8<-- "crew-worker-homes.md"
5. **Invite each worker yourself.** The user naming a session or checkout for the crew is the
   authorisation to invite it; invite nobody else. Use the session's callboard handle as its
   member name (or the default handle it will join under, when it has none yet), and send the invitation (format
   in `references/brief.md`) by the first route that reaches it:
   - its handle in `callboard who`: `callboard dm <handle> "crew invite …"`;
   - otherwise give the user the start line; when a session is already open in that checkout,
     only its second line. Never reach a session outside callboard:
     ```
     cd <path>, start an agent session, name it <name>, then:
     crew join <your handle>
     ```
   The join command in the invitation is `crew join <your handle>` for a checkout you ran
   `crew add` on, and `crew join <lead checkout path> [--dependency]` for one you did not.
6. **Wait for every hello** in the chat, then run `crew status`. Setup is done when every member
   shows `joined` and is level with `I`, and each hello reported a green check command or the
   reused baseline. A red baseline is the lead's to fix before any brief goes out.

--8<-- "crew-lead-loop.md"

## Peers mode

Nobody assigns work. Every member, the host included, follows this loop:

1. **Claim** an aspect in the chat before working on it: `claim: <aspect> — <files or area>`.
   Read the chat first and pick something unclaimed; if two claims overlap, the later one moves.
2. Work on it in your own checkout. Post findings others need as you go, with an @mention only
   when someone must act on them.
3. **When a change is ready,** commit, run `crew sync --rebase` and the check command, and post
   `@<host> ready: <aspect> <sha> — <check summary>`.
4. The host runs `crew integrate <name>` and its own check run, as in "Lead: the loop" step 4,
   judging only that the commits match the claim and the check is green. It decides nothing
   about the work itself.
5. A decision that needs the user goes to the user from whichever session the user is talking to.

## Worker: join (`crew join [LEAD]`)

The user invoking this, or a `crew invite` from a lead, is the authorisation to take briefs from
that lead, and nothing more. Accept an invitation without asking the user: the user asked the lead
for this session. Tell the user in one line which crew you joined and who leads it. The crew rules
still bind: no push, no repo the brief does not name, and anything that needs the user's consent
goes to the user.

1. Run `crew join`, passing the lead's handle when the user gave one. The script finds the lead
   from the invitation `crew add` left in this checkout; a name that does not match that lead is
   refused. With no invitation, pass the lead's checkout path instead (from the `crew invite`
   or the user): that registers this checkout under its
   directory name, or `--name`. It also refuses the wrong branch, and catches up to the lead. Its
   last line names the crew chat.
   A dependency member is not caught up: `crew join` prints that it keeps its own branch.
2. **Join the chat:** `callboard who`, joining as the member name if no row is starred, then
   `callboard group join <chat>` and `callboard read group:<chat>`.
3. **Baseline.** If `HEAD` is the sha of the lead's `baseline` post, reuse that result. Otherwise
   run the project's check command (a dependency runs its own) and keep its pass/fail summary.
4. **Post the hello** in the chat, mentioning the lead (format in `references/brief.md`). Then
   end the turn. Idle is the correct state.

--8<-- "crew-worker-loop.md"

## Examples

### Example: the user sets up a crew by hand

User, in the `app/dev1` checkout of the `app` repository: *"crew: I'll review with you here, dev2
and dev3 implement."*

Actions:
1. `callboard who` shows `app1` starred. `crew init --session app1 --chat crew-app`,
   `callboard group create crew-app --open --project app`, the check command on `main`, and the
   `baseline` post. Then `crew add app2 ../dev2`, `crew add app3 ../dev3`.
2. Both sessions are on callboard as `app2` and `app3`, so dm each a `crew invite` naming
   `crew join app1`. Both join `group:crew-app`, are level with the baseline sha, and post
   hellos; `crew status` shows both joined and level.
3. As the review settles things, write `.git/crew/briefs/B-1.md` for the settings screen and send
   app2 `brief <path>`, and `B-2.md` for sync errors to app3.
4. app2 reports. `crew integrate app2 --dry-run` matches the report;
   `crew integrate app2 --skip app3` lands 4 commits; the lead's check run is green.

Result: `main` in dev1 carries both batches, dev2 is level again, and nothing was pushed.

--8<-- "crew-examples-troubleshooting.md"

### A brief or report never arrives
**Cause:** the post did not @mention the recipient, or the recipient's session is unreachable
(`callboard who` shows its route as `-`, or it was started outside the launcher).
**Solution:** post again with the mention. For an unreachable session, the user restarts it
through the launcher and it joins again; until then use manual relay. Nothing is lost:
`callboard read group:<chat>` shows everything posted.
