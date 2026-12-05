# Bellhop launch checks

## One live Enki round trip

From the `ac` checkout, in a bellhop-visible agent session:

```sh
fleet/smoke/enki --slimemold ../../slimemold/dev1/.venv/bin/slimemold
```

Omit `--slimemold` if the CLI is on `PATH`. From your own terminal outside an agent session, add `--human`. This invokes the model; the unit tests below do not.

The runner needs Python 3.11+, `bellhop`, `callboard`, `hooklinesinker`, `tmux`, `claude` and `sops` on `PATH`. Configure the **separate fleet SOPS file** in the account owner's `~/fleet/launcher.toml` before using the Claude runner or onboarding command:

```toml
sops_file = "~/fleet/secrets.yaml"
```

The TOML contains a path, not credentials. The encrypted SOPS file must supply a fleet-only `CLAUDE_CODE_OAUTH_TOKEN` for this runner. The smoke harness does not receive GitHub credentials, including the review-account tokens. Codex and Pi use their fleet-home logins. The launcher will not fall back to the Studio store, use an inherited token, or use a symlink as the configured file. It checks paths and file metadata, not what the operator encrypted. The credential helper starts with an allowlisted environment. Both it and the harness put this checkout's `bin/` first on `PATH` and discard empty or relative search directories. Selecting a different store isolates the launch environment; it does not change the OS user's access to other files.

Use a **dedicated, already-onboarded** Claude configuration directory and an empty working directory, by default `~/fleet/smoke/enki/{claude,work}`. `--smoke-home DIR` selects a different parent. The only inputs reused from that directory are `claude/` and `work/`; the test generates its own synthetic three-layer agent definition. First-use theme, login and workspace trust screens must be completed by the operator in the same Claude home and workspace before an unattended test.

For a fleet-home transport check, add `--fleet-home DIR`, using the `CLAUDE_CONFIG_DIR` reported by `fleet-sync --env`. This uses the rendered fleet hooks and permission mode without replacing them. The work directory stays empty, and only the bellhop relay and two fixed smoke tools are connected; this does not exercise a working steward's shell or GitHub credentials.

If the fleet home stops at a first-run screen, run `fleet/smoke/enki --onboard --fleet-home DIR` yourself in a terminal. Choose the theme, finish the first-run UI, and exit at the empty prompt without assigning work. This uses the same home, workspace and provider credential; it doesn't send a Callboard message.

Each invocation runs `slimemold sync`, then `bellhop launch enki`, on a new private tmux socket with separate bellhop and Callboard stores. When Enki is reachable and has joined Callboard, the operator sends a DM with a fresh challenge. The two smoke tools register the session and reply to that fixed challenge; neither accepts arguments. Both sides look up messages in **history**: an inline ping can mark a message read before the receiving tool runs.

`PASS` means the delivery receipt was confirmed or read, exactly one reply had the expected sender, parent ID and body, and the test session was gone from tmux and bellhop. The printed private `/tmp/enki-smoke-*` directory contains the run's synthetic inputs, message stores and, on success, `result.json`. It can be removed after inspection. A failed launch or reply still triggers teardown of the test's own tmux session.

## Dev account identity and signing

Run `fleet/smoke/dev-identity` for the fixed, non-agent check. It requires the configured fleet store but no model credential. It checks the default and org dev tokens separately using `gh api user`, creates a signed empty commit in a temporary local clone, and verifies the signature against the dev account's published SSH signing keys. The clone is removed after verification. Git's network transports are disabled for the probe. No push or PR operation is performed, and neither GitHub identity is forwarded to a model. A successful identity check establishes who each token acts as, not what it can do to any particular repository.

## Wrapper scope

- **Claude:** manual permission checks, no built-in tools, only the bellhop relay and the fixed smoke MCP server. Restricted mode suppresses the cross-session socket the relay needs. The runner injects credentials through `sops-exec`; the wrapper passes only a Claude provider credential to the harness, never the GitHub token or SSH agent. This is a transport test, not a working steward profile.
- **Codex:** the app server gets the model, reasoning effort and developer instructions; its UI connects to the local Unix socket. Uses a read-only sandbox and disables the shell tool. Use synthetic, non-secret instructions: Codex receives the developer text as a process argument. Do not configure external tool servers in the test home.
- **Pi:** loads only `bellhop.ts` and `hooklinesinker-pi.ts` in the test home's `extensions/`. Built-in tools and MCP are disabled. Prepare both integrations before launch.

The Enki command does not start Codex or Pi. Run the offline checks from the checkout:

```sh
python3 -m unittest discover -s tests -p test_fleet_smoke.py
python3 -m unittest discover -s tests -p test_enki_roundtrip.py
python3 -m unittest discover -s tests -p test_fleet_store.py
python3 -m unittest discover -s tests -p test_fleet_identity.py
```
