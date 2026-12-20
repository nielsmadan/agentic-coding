import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import tomllib


PROFILE = "studio-agents"
# Loadout 0.14 rejects unknown machine-config keys and harness names.
REGISTRATION_KEYS = {"source", "profile", "harnesses"}
KNOWN_HARNESSES = {"claude", "codex", "cursor", "devin", "droid", "opencode", "pi"}


def parse_toml(path, content):
    try:
        return tomllib.loads(content.decode())
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def read_registration(path):
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        return None, {}
    registration = parse_toml(path, original)
    unknown_keys = sorted(registration.keys() - REGISTRATION_KEYS)
    if unknown_keys:
        raise ValueError(f"{path}: unknown key(s) {', '.join(unknown_keys)}")

    source = registration.get("source")
    if not isinstance(source, str) or not source:
        raise ValueError(f"{path}: source must be a non-empty string naming a directory")
    source_path = Path(source).expanduser()
    if not source_path.is_absolute():
        raise ValueError(f"{path}: source {source!r} must be an absolute path")
    try:
        source_path.resolve()
    except (OSError, ValueError, RuntimeError) as error:
        raise ValueError(f"{path}: invalid source {source!r}: {error}") from error

    profile = registration.get("profile")
    if profile is not None and (not isinstance(profile, str) or not profile):
        raise ValueError(f"{path}: profile must be a non-empty string")

    harnesses = registration.get("harnesses")
    if harnesses is not None:
        if not isinstance(harnesses, list) or not harnesses or not all(
            isinstance(harness, str) for harness in harnesses
        ):
            raise ValueError(f"{path}: harnesses must be a non-empty list of strings")
        if len(set(harnesses)) != len(harnesses):
            raise ValueError(f"{path}: harnesses contains duplicate entries")
        unknown_harnesses = sorted(set(harnesses) - KNOWN_HARNESSES)
        if unknown_harnesses:
            raise ValueError(f"{path}: unknown harness(es) {', '.join(unknown_harnesses)}")
    return original, registration


def select_source(explicit, ac_root, registration):
    source = Path(explicit or registration.get("source", ac_root)).expanduser()
    target = source.resolve(strict=True)
    for name in ("loadout.toml", f"{PROFILE}.toml"):
        path = target / name
        parse_toml(path, path.read_bytes())
    return source.absolute()


def write_registration(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), mode)
            handle.write(data)
            handle.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def fleet_registration(config_home):
    config = config_home / "loadout/config.toml"
    if any(path.is_symlink() for path in (config_home, config.parent, config)):
        raise ValueError(f"{config}: fleet registration must stay in the fleet config directory")
    return config


def reconcile(explicit, ac_root, fleet_home):
    config_home = fleet_home / "config"
    config = fleet_registration(config_home)
    _, registration = read_registration(config)
    select_source(explicit, ac_root, registration)
    if shutil.which("loadout") is None:
        raise ValueError("loadout not found on PATH")

    env = {
        **os.environ,
        "XDG_CONFIG_HOME": str(config_home),
        "CLAUDE_CONFIG_DIR": str(fleet_home / "claude"),
        "CODEX_HOME": str(fleet_home / "codex"),
        "PI_CODING_AGENT_DIR": str(fleet_home / "pi/agent"),
    }
    config.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(config.parent, os.O_RDONLY)
    try:
        # Trust and Pi export also write files produced by Loadout.
        fcntl.flock(fd, fcntl.LOCK_EX)
        _, registration = read_registration(fleet_registration(config_home))
        source = select_source(explicit, ac_root, registration)
        sync_ac(ac_root, source, env, fd)
        subprocess.run(
            [
                ac_root / "bin/fleet-codex-trust",
                fleet_home / "codex/config.toml",
                fleet_home.parent / "repos",
            ],
            check=True,
        )
        subprocess.run(
            ["bellhop", "integration", "export", "pi", "--to", fleet_home / "pi/agent/extensions"],
            check=True,
        )
    finally:
        os.close(fd)
    return 0


def sync_ac(ac_root, source, env, lock_fd):
    command = [ac_root / "sync.sh", "--fleet-loadout", source]
    process = None
    interruption = None
    forwarded = False

    def forward_pending():
        nonlocal forwarded
        if interruption is None or process is None or forwarded:
            return
        forwarded = True
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def relay(signum, _frame):
        nonlocal interruption
        if interruption is None:
            interruption = signum
            forward_pending()

    handlers = {
        signum: signal.signal(signum, relay)
        for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
    }
    try:
        # A signal during Popen waits for the child handle before it is forwarded.
        with subprocess.Popen(command, env=env, pass_fds=(lock_fd,), start_new_session=True) as process:
            forward_pending()
            status = process.wait()
    finally:
        for signum, handler in handlers.items():
            signal.signal(signum, handler)
    if interruption is not None:
        raise SystemExit(128 + interruption)
    if status:
        raise subprocess.CalledProcessError(status, command)


def interrupted(signum, _frame):
    raise SystemExit(128 + signum)


def render(config, source):
    original, registration = read_registration(config)
    command = ["loadout", "sync", "--global"]
    if registration.get("source") == source and registration.get("profile") == PROFILE:
        return subprocess.run(command).returncode

    value = json.dumps(source, ensure_ascii=False).replace("\x7f", r"\u007f")
    contents = f"source = {value}\nprofile = \"{PROFILE}\"\n"
    if "harnesses" in registration:
        contents += f"harnesses = {json.dumps(registration['harnesses'])}\n"
    mode = stat.S_IMODE(config.stat().st_mode) if original is not None else 0o600
    status = 1
    try:
        write_registration(config, contents.encode(), mode)
        status = subprocess.run(command).returncode
        return status
    finally:
        if status != 0:
            if original is None:
                config.unlink(missing_ok=True)
            else:
                write_registration(config, original, mode)


def main(action, source, *args):
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    if action == "reconcile":
        ac_root, fleet_home = map(Path, args)
        return reconcile(source, ac_root, fleet_home)
    config = fleet_registration(Path(os.environ["XDG_CONFIG_HOME"]))
    return render(config, source)

if __name__ == "__main__":
    try:
        result = main(*sys.argv[1:])
    except subprocess.CalledProcessError as error:
        result = error.returncode
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"fleet-sync: {error}")
    sys.exit(result if result >= 0 else 128 - result)
