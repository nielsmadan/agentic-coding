import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import UUID

PI_VERSION = "1.11.0"
SELECTOR = re.compile(r"[A-Za-z0-9@][A-Za-z0-9_.@:/-]{0,255}")
CATALOG_HEADER = ["provider", "model", "context", "max-out", "thinking", "images"]
SHELL_ENV = (
    "HOME",
    "PATH",
    "ZDOTDIR",
    "AC_DIR",
    "LANG",
    "LC_ALL",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_CACHE_HOME",
    "XDG_STATE_HOME",
    "TMPDIR",
    "AGENT_FORCE_SANDBOX",
    "AGENT_REQUIRE_SANDBOX",
    "AGENT_REQUIRE_SECRETS",
    "SOPS_SECRETS",
    "SOPS_AGE_KEY_FILE",
)
HANDOFF = "@ac_pi_checkpoint_handoff"
GUARD = Path(__file__).with_name("pi_checkpoint_guard.mjs").resolve()
PI_COMMAND = """(( $+functions[pi] )) || exit 78
export PI_CODING_AGENT_DIR="$1"
if [[ -n $2 ]]; then export SOPS_SECRETS="$2"; fi
if [[ -n $3 ]]; then export SOPS_AGE_KEY_FILE="$3"; fi
shift 3
pi --agent-dir "$PI_CODING_AGENT_DIR" "$@"
"""
PANE_COMMAND = """cd -- "$1" || exit
shift
if [ -n "$TMUX" ] && [ -n "$TMUX_PANE" ]; then
    set -- "TMUX=$TMUX" "TMUX_PANE=$TMUX_PANE" "$@"
fi
exec /usr/bin/env -i "TERM=${TERM:-screen}" "$@"
"""


class Refusal(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def canonical_path(value):
    path = Path(value)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Expected a canonical absolute path.")
    return path


def read_receipt(stream):
    try:
        receipt = json.load(stream)
        if (
            type(receipt["version"]) is not int
            or receipt["version"] != 1
            or receipt["status"] not in ("created", "already_created")
            or receipt["harness"] != "pi"
            or not re.fullmatch(r"[a-f0-9]{32}", receipt["operation_id"])
            or str(UUID(receipt["session_id"])) != receipt["session_id"]
            or not all(
                SELECTOR.fullmatch(receipt[key])
                for key in ("destination_provider", "destination_model")
            )
        ):
            raise ValueError
        home, cwd, child = (
            canonical_path(receipt[key])
            for key in ("destination_home", "cwd", "native_path")
        )
        if not (
            home.is_dir()
            and cwd.is_dir()
            and child.is_file()
            and child.is_relative_to(home / "sessions")
            and child.suffix == ".jsonl"
        ):
            raise ValueError
        with child.open(encoding="utf-8") as file:
            header = json.loads(file.readline(65537))
        if (header["type"], header["version"], header["id"], header["cwd"]) != (
            "session",
            3,
            receipt["session_id"],
            receipt["cwd"],
        ):
            raise ValueError
    except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
        raise Refusal(
            "invalid_receipt", "Expected an exact v1 Pi checkpoint receipt."
        ) from None
    return {
        key: receipt[key]
        for key in (
            "operation_id",
            "session_id",
            "destination_home",
            "cwd",
            "native_path",
            "destination_provider",
            "destination_model",
        )
    }


def run(argv, cwd, env=None):
    return subprocess.run(
        argv,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
        env=env,
    ).stdout


def pi_command(receipt, env, *arguments):
    return [
        "zsh",
        "-ic",
        PI_COMMAND,
        "tmx-pi-checkpoint",
        receipt["destination_home"],
        env.get("SOPS_SECRETS", ""),
        env.get("SOPS_AGE_KEY_FILE", ""),
        *arguments,
    ]


def wrapper_environment():
    return {
        "HOME": str(Path.home()),
        "PATH": os.defpath,
        **{key: os.environ[key] for key in SHELL_ENV if key in os.environ},
    }


def require_model(receipt, env):
    try:
        version = run(
            pi_command(receipt, env, "--version"), receipt["cwd"], env
        ).strip()
        if version != PI_VERSION:
            raise Refusal(
                "unsupported_pi", f"The checkpoint launcher requires Pi {PI_VERSION}."
            )
        lines = run(
            pi_command(receipt, env, "--offline", "--list-models"), receipt["cwd"], env
        ).splitlines()
    except subprocess.CalledProcessError as error:
        if error.returncode == 78:
            raise Refusal(
                "launch_policy_unavailable", "The configured Pi wrapper could not run."
            ) from None
        raise Refusal(
            "inventory_unavailable",
            "Could not read the destination Pi model inventory.",
        ) from None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise Refusal(
            "inventory_unavailable",
            "Could not read the destination Pi model inventory.",
        ) from None
    if lines and lines[0].startswith("No models available."):
        raise Refusal("model_unavailable", "Pi has no available destination models.")
    if not lines or lines[0].split() != CATALOG_HEADER:
        raise Refusal(
            "inventory_unavailable", "Pi did not report its available model table."
        )
    pair = receipt["destination_provider"], receipt["destination_model"]
    normalized = tuple(part.lower() for part in pair)
    matches = [
        row[:2]
        for line in lines[1:]
        if len(row := line.split()) == len(CATALOG_HEADER)
        and tuple(part.lower() for part in row[:2]) == normalized
    ]
    if matches != [list(pair)]:
        raise Refusal(
            "model_unavailable",
            "The exact destination provider and model are unavailable.",
        )


def socket_identity(path):
    try:
        info = path.lstat()
    except OSError:
        return None
    if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
        return [info.st_dev, info.st_ino]
    return None


def publish_intent(path, intent):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temp = Path(file.name)
            json.dump(intent, file)
            file.flush()
            os.fsync(file.fileno())
        os.link(temp, path)
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if not (
            stat.S_ISREG(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.getuid()
            and info.st_size <= 4096
        ):
            raise Refusal(
                "launch_ambiguous",
                "The launch record is not a private operation record.",
            )
        return file.read(4097)


def pane_command(receipt, env, answer):
    provider, model = receipt["destination_provider"], receipt["destination_model"]
    environment = env | {
        "AC_PI_CHECKPOINT_ACK": str(answer),
        "AC_PI_CHECKPOINT_PROVIDER": provider,
        "AC_PI_CHECKPOINT_MODEL": model,
        "AC_PI_CHECKPOINT_SESSION": receipt["native_path"],
    }
    return [
        "/bin/sh",
        "-c",
        PANE_COMMAND,
        "tmx-pi-checkpoint",
        receipt["cwd"],
        *(f"{key}={value}" for key, value in environment.items()),
        *pi_command(
            receipt,
            env,
            "--provider",
            provider,
            "--model",
            f"{provider}/{model}",
            "--session",
            receipt["native_path"],
            "--extension",
            str(GUARD),
        ),
    ]


def tmux_literal(argument):
    # tmux treats a final semicolon in an argv token as a command separator.
    return argument[:-1] + r"\;" if argument.endswith(";") else argument


def confirm_start(answer):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            observed = read_private(answer)
        except FileNotFoundError:
            observed = ""
        if observed == "ready\n":
            return
        if observed == "mismatch\n":
            raise Refusal(
                "model_mismatch",
                "Pi opened a different model or session from the verified receipt.",
            )
        time.sleep(0.05)
    raise Refusal(
        "launch_ambiguous", "Pi did not confirm the verified model and session."
    )


def confirmation_path(receipt, marker):
    return Path(receipt["native_path"]).with_name(f".ac-checkpoint-{marker}.ready")


def launch(receipt, socket, state):
    operation = receipt["operation_id"]
    name = f"pi-checkpoint-{operation}"
    fingerprint = hashlib.sha256(
        json.dumps(receipt, sort_keys=True).encode()
    ).hexdigest()
    intent_path = state / f"{operation}.json"
    identity = socket_identity(socket)
    if identity is None:
        if os.path.lexists(intent_path):
            raise Refusal(
                "launch_ambiguous",
                "The operation's original tmux server is unavailable.",
            )
        raise Refusal(
            "tmux_unavailable", "Expected an existing tmux socket owned by this user."
        )
    tmux = ["tmux", "-S", str(socket), "-N"]

    def query(*args):
        if socket_identity(socket) != identity:
            raise Refusal("launch_ambiguous", "The tmux server socket changed.")
        answer = run([*tmux, *args], receipt["cwd"]).strip()
        if socket_identity(socket) != identity:
            raise Refusal("launch_ambiguous", "The tmux server socket changed.")
        return answer

    def reconcile(status):
        previous = json.loads(read_private(intent_path))
        if previous.get("receipt") != fingerprint:
            raise Refusal(
                "operation_conflict",
                "This operation is bound to another checkpoint receipt.",
            )
        marker = previous.pop("marker", None)
        if (
            previous != intent
            or not isinstance(marker, str)
            or not re.fullmatch(r"[a-f0-9]{32}", marker)
        ):
            raise Refusal(
                "launch_ambiguous",
                "This operation is bound to a different tmux server.",
            )
        confirm_start(confirmation_path(receipt, marker))
        panes = query(
            "list-panes",
            "-s",
            "-t",
            f"={name}",
            "-F",
            "#{session_id} #{pane_id} #{pane_pid} #{pane_dead} #{" + HANDOFF + "}",
        )
        targets = []
        for line in panes.splitlines():
            match = re.fullmatch(
                r"(\$[0-9]+) (%[0-9]+) ([1-9][0-9]*) 0 ([0-9a-f]+:[0-9]+)", line
            )
            if match and match[4] == f"{marker}:{match[3]}":
                targets.append((match[1], match[2]))
        if len(targets) != 1:
            raise Refusal(
                "launch_ambiguous", "Could not verify the operation's tmux pane."
            )
        return {
            "version": 1,
            "status": status,
            "operation_id": operation,
            "session_id": receipt["session_id"],
            "tmux_session": name,
            "tmux_target": targets[0][0],
            "tmux_pane": targets[0][1],
            "tmux_socket": str(socket),
        }

    try:
        server = query("display-message", "-p", "#{pid} #{start_time}")
        if not re.fullmatch(r"[1-9][0-9]* [1-9][0-9]*", server):
            raise Refusal("tmux_unavailable", "Could not identify the tmux server.")
        intent = {
            "receipt": fingerprint,
            "socket": str(socket),
            "identity": identity,
            "server": server,
        }
        if os.path.lexists(intent_path):
            return reconcile("already_launched")
        env = wrapper_environment()
        require_model(receipt, {**env, "TERM": "dumb"})
        if not GUARD.is_file():
            raise Refusal(
                "launch_policy_unavailable",
                "The managed Pi launch guard is unavailable.",
            )
        marker = secrets.token_hex(16)
        if not publish_intent(intent_path, intent | {"marker": marker}):
            return reconcile("already_launched")
        answer = confirmation_path(receipt, marker)
        try:
            reported = query(
                "new-session",
                "-d",
                "-E",
                "-P",
                "-F",
                "#{pane_id} #{pane_pid}",
                "-s",
                name,
                "--",
                *(tmux_literal(arg) for arg in pane_command(receipt, env, answer)),
            )
            match = re.fullmatch(r"(%[0-9]+) ([1-9][0-9]*)", reported)
            if match is None:
                raise Refusal(
                    "launch_ambiguous", "tmux did not identify the launched Pi pane."
                )
            query("set-option", "-p", "-t", match[1], HANDOFF, f"{marker}:{match[2]}")
        except subprocess.SubprocessError:
            pass
        return reconcile("launched")
    except (
        AttributeError,
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        subprocess.SubprocessError,
    ):
        raise Refusal(
            "launch_ambiguous",
            "Could not reconcile the launch with the original tmux server.",
        ) from None


def resume_checkpoint(args):
    try:
        receipt = read_receipt(sys.stdin)
        try:
            socket, state = Path(args.socket), Path(args.launch_state)
            if not (socket.is_absolute() and state.is_absolute()):
                raise ValueError
            socket, state = socket.resolve(), state.resolve(strict=True)
            info = state.stat()
            if not (
                stat.S_ISDIR(info.st_mode)
                and stat.S_IMODE(info.st_mode) == 0o700
                and info.st_uid == os.getuid()
            ):
                raise ValueError
        except (OSError, RuntimeError, ValueError):
            raise Refusal(
                "invalid_destination",
                "Expected absolute paths to a tmux socket and a private launch state directory.",
            ) from None
        print(json.dumps(launch(receipt, socket, state)))
        return 0
    except Refusal as error:
        print(
            json.dumps(
                {
                    "version": 1,
                    "status": "refused",
                    "error": {"code": error.code, "message": str(error)},
                }
            )
        )
        return 1
