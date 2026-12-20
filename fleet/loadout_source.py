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
    if not isinstance(registration.get("source"), str) or not registration["source"]:
        raise ValueError(f"{path}: expected a non-empty source")
    return original, registration


def select_source(explicit, ac_root, registration):
    source = Path(explicit or registration.get("source", ac_root)).expanduser()
    if not explicit and not source.is_absolute():
        raise ValueError(f"registered Loadout source must be absolute: {source}")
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
    with subprocess.Popen(command, env=env, pass_fds=(lock_fd,), start_new_session=True) as process:
        try:
            status = process.wait()
        except (KeyboardInterrupt, SystemExit):
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            process.wait()
            raise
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
