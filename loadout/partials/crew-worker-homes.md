4. **Choose each worker's home.** One worker per independent area with enough work to keep it
   busy, usually 1 or 2, rarely more than 3.
   - **Existing sibling clone** (`../dev2` beside the lead's `dev1`, and the like), when the user keeps them.
     Register it with `crew add <name> <resolved path>`. Use the user's worker name when
     supplied, otherwise the checkout's name.
   - **New worktree** otherwise: `crew add w1 --new-worktree` creates `../<repo>-w1` on
     `crew/w1`. The user's yes to the setup authorises creating it.
   - **A dependency's checkout**, in another repo: `crew add <name> <path> --dependency`. Its
     worker keeps the branch the checkout has, `main` included.

   `crew add` also leaves an invitation in the worker's checkout naming this lead, so the
   worker never needs the lead's path. A worker the user already started in an existing clone
   can skip `crew add`: `crew join <lead checkout path>` registers it, with the same checks
   (`--dependency` for a checkout of another repo).
