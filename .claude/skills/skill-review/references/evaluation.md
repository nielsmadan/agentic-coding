# Paired live evaluation

Use SkillEvaluator Tier 3 when `--eval` was requested. It runs the same tasks
with and without the skill in isolated environments. Keep ordinary lint and
the skill-catalog trigger test as part of the review.

## Prepare the cases

- Reuse a dataset in `benchmark/skill-evals/<name>/` when it covers the skill's
  current behavior. For a new case, use the session evidence from step 4 to
  reproduce a real failure with a small synthetic fixture. Author realistic
  requests and success criteria before the run.
- Each dataset directory contains `evals.json` with `skill_name` and an `evals`
  array. Give each case an `id`, a user-style `prompt`, an outcome-oriented
  `expected_output`, and `assertions` for observable behavior. Add input files
  under `files/` and list their paths relative to the dataset directory.
  Include a near-miss request with `expected_skill: null` to test activation.
  All outcome criteria must be achievable by either arm.
- Use synthetic data or shareable minimal extracts. Preserve the behavior that
  made a real session fail while removing private details and credentials from
  the prompt and fixtures. Keep session transcripts in their local stores.
- Start with a few cases and one attempt per case for a trial. Use more cases
  and repeat attempts when a decision depends on the measured improvement.
  Stage any necessary companion skills or runtime dependencies identically
  in both arms. Use fixtures for stateful operations and external services.

For an example, see [review-comments cases](../../../../benchmark/skill-evals/review-comments/evals.json).
Keep reusable, shareable fixtures under `benchmark/skill-evals/` and ad hoc
datasets under the ignored `tmp/skill-evals/`.

## Run a comparison

From the repository root, prepare a copy of the current skill and its dataset.
`prepare_eval.py` uses the project's pinned Loadout renderer for global and kit
skills, preserving supporting files and rendering shared partials for the
selected harness. Repo-local skills use their source tree. It prints a fresh
skill directory under `tmp/skill-evals/`.

The following is the tested OpenCode route through OpenRouter. Use the
configured model and grader you intend to evaluate, and record their exact IDs.
Choose a provider appropriate for the skill and fixture contents, using an
approved local model for private material.

```bash
(
  set -e
  eval_skill=$(timeout 120 uv run --python 3.13 --no-project \
    --with-requirements publish/requirements.txt \
    python3 .claude/skills/skill-review/scripts/prepare_eval.py \
    loadout/skills/review-comments)

  export SKILL_EVAL_LLM_PROVIDER=openai-compatible
  export SKILL_EVAL_LLM_BASE_URL=https://openrouter.ai/api/v1
  export SKILL_EVAL_LLM_API_KEY="$OPENROUTER_API_KEY"
  export SKILL_EVAL_LLM_MODEL=openai/gpt-6.2-sol
  evaluator=(uv run --python 3.13 --no-project --with 'skillevaluator[tier3]==1.5.0' skillevaluator)
  agent_model=opencode=openai/meta/muse-ember

  timeout 120 "${evaluator[@]}" tier3 validate "$eval_skill" --strict
  timeout 60 "${evaluator[@]}" doctor --env-mode docker --agents opencode \
    --agent-model "$agent_model"
  timeout --signal=INT --kill-after=30s 900 "${evaluator[@]}" tier3 evaluate "$eval_skill" \
    --env-mode docker --agents opencode --agent-model "$agent_model" \
    --n-attempts 1 --n-concurrent 2 --results-dir tmp/skill-evals/results
)
```

Provide a different dataset directory as the second positional argument to
`prepare_eval.py`. For another agent, choose the matching `--harness` when
preparing the skill (`claude`, `codex`, or `opencode`) and configure the
corresponding evaluator provider and agent model. Resolve Docker connection
errors with the `colima` skill and use the credentials already available
through environment injection.

## Interpret and repeat

Read the saved HTML report and both arms' actual responses and trajectories.
Check scored attempt coverage, skill activation, false positives, and the
specific behavioral differences. The built-in grader evaluates text evidence.
Visual tasks need independently verified, screen-specific assertions or a
grader that can inspect the images.

Keep the dataset, exact models, original fresh baseline run ID and latest
with-skill run ID for later comparisons. After an approved edit, prepare the
revised source again and repeat the same command with
`--compare-to PREVIOUS_RUN_ID --reuse-baseline BASELINE_RUN_ID` on the evaluate
step. Reuse the original fresh baseline across successive revisions. Use the
same dataset, attempt count, runtime settings and results directory. A change
to the cases, model or runtime starts a new paired comparison.

Report a failed or incomplete evaluation as a coverage gap, and inspect its
actual failure before retrying. When the evidence is limited, report the
observed behavior and sample size. Use the shared review rubric to grade any
verified skill defects.

Official references for the pinned release are the [dataset format](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/docs/eval-datasets.mdx),
[live evaluation](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/docs/tier3-live-evaluation.mdx),
and [run controls](https://github.com/NVIDIA/SkillEvaluator/blob/v1.5.0/docs/tier3-run-reference.mdx).
