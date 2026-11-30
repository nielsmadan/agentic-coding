Start checking prerequisites as soon as the task and its acceptance criteria
identify them. Use the project's documented setup and exercise each required
dependency from the session, checkout, or target that will use it. Use the
smallest real operation that proves it works. If the final path needs code or a
checkout that will exist only after approval, use the current baseline or a
representative smoke test to prove the prerequisites. Record how to repeat the
check in the final setup.

- **Device testing.** Claim the intended target through Splashdown if the project
  uses it. Build, install, and launch the current app on that target. Use the
  project's device-control tool to perform an interaction and observe the result.
  If the app needs a local backend, start the checkout's stack with its assigned
  ports and verify a request from the app reaches that instance and succeeds.
- **Crew coordination.** Send a setup-only message to each crew member the run
  depends on and receive a reply through the routes the work will use. In a
  Callboard group, @mention the recipient in each direction. An earlier exchange
  counts if it exercised the same routes both ways.
- **Other prerequisites.** Use judgment about what the task needs, such as a
  baseline build or test, signing, test credentials, seed data, or a development
  service. Verify the ones the run depends on.

Keep setup reversible and within the task's authorized scope. Preserve tracked
files and Git state unless the user has authorized a specific setup change. Save
implementation edits and work briefs for after the go-ahead.

Fix recoverable setup failures and repeat the affected checks. If a required
prerequisite remains blocked, report the failed check, what's needed, and any
workable alternative. Ask for implementation approval once the agreed plan's
required checks pass. Carry the setup details into implementation and QA.
Refresh checks affected by a plan change or expired resource before proceeding,
and release claims and stop temporary services when the run no longer needs them.
