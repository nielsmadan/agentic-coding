# Review grading policy

## Review grading

[Shared review grading rubric](../loadout/kits/partials/review-grading.md)

## Application

Loadout expands the rubric into global and kit skills that prioritize review findings. The
repository-local `skill-review` reads the same file directly. Edit the shared file to change
the policy. Keep evidence requirements and domain checklists with the skills that use them.

`review-plan` does not carry the rubric. A plan has no verified paths or demonstrated failures to
grade, so it sorts findings by plan disposition instead: Rework, Amend, Decide, Watch.

`code-review` maps `critical`, `should`, and `suggestion` to the three tiers. Its comprehensive
verification and likelihood triage remain separate from impact; rare catastrophic failures are still
considered. In quick mode the integrated reviewer verifies its findings directly.

Comment cleanup, tidy-up operations, and historical narratives are not graded findings. Their
operation categories stay intact. Likewise, lint errors/warnings, CVSS ratings, review evidence
marks, rollout gates, and implementation status are not review-priority tiers. Review-todo retains
an imported review's original label as source metadata and records the normalized priority
separately.
