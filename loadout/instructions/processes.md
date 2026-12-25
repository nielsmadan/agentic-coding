## Process diagnostics

When it is unclear what launched a process, owns a port, or keeps restarting, start with
`witr --pid <pid>` or `witr --port <port>`. Use `witr --file <path>` for a file holder and
`witr --pid <pid> --tree` for ancestry. These plain-text forms show no environment.

**`--json` includes the full environment of the process and every ancestor**, even without
`--env`. When you need JSON, keep only named fields:

```bash
witr --pid <pid> --json | jq '{Process: .Process | {PID, PPID, Command, Cmdline, Exe, User, WorkingDir, StartedAt, Service}, Ancestry: [.Ancestry[]? | {PID, PPID, Command, Exe}], Source: .Source | {Type, Name, Description, UnitFile}, Warnings, Error}'
```

Never pass `--env`. If witr is unavailable or inconclusive, follow up with `ps`, `lsof`,
`launchctl`, or the launch logs; ancestry cannot recover an exited parent.

**Never print arguments with `pgrep` or `ps`:** no `pgrep -fl`, no `ps aux` or `ps -ef`, no
`ps` with `command` or `args`. For a process that changed its title, as Pi does, they can show
its environment, tokens included. Use `pgrep -l` or `ps -o pid,lstart,comm -p <pid>`, and
`witr --pid <pid>` when you need the command.
