import os
import stat
from pathlib import Path


def machine_path(value, home):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("expected a non-empty local path")
    path = home / value[2:] if value.startswith("~/") else Path(value)
    if not path.is_absolute():
        raise ValueError("expected an absolute path or a path starting with ~/")
    return path


DEFAULT_SLIMEMOLD_ENV = "/opt/tools/slimemold/current"


def settings_from_config(home):
    import tomllib

    config = home / "fleet/launcher.toml"

    def open_config(path, flags):
        return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)

    with open(config, "rb", opener=open_config) as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o022
            or info.st_nlink != 1
        ):
            raise ValueError(
                "fleet/launcher.toml must be a user-owned regular file writable only by its owner"
            )
        try:
            settings = tomllib.load(stream)
        except ValueError:
            raise ValueError("invalid TOML in fleet/launcher.toml") from None
    if "sops_file" not in settings or set(settings) - {"sops_file", "slimemold_env"}:
        raise ValueError(
            "fleet/launcher.toml must contain sops_file and at most slimemold_env"
        )
    return settings


def store_path_from_config(home):
    return machine_path(settings_from_config(home)["sops_file"], home)


# Resolved, so a session keeps the Slime Mold version it started with across deploys.
def slimemold_env_from_config(home):
    value = settings_from_config(home).get("slimemold_env", DEFAULT_SLIMEMOLD_ENV)
    return machine_path(value, home).resolve(strict=True)


def configured_store(home, inherited_store=None):
    path = store_path_from_config(home)
    if path.is_symlink():
        raise ValueError("sops_file must not be a symlink")
    store = path.resolve(strict=True)
    metadata = store.stat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o022:
        raise ValueError(
            "sops_file must be a regular file not writable by group or others"
        )
    forbidden = [home / ".config/sops/secrets.yaml"]
    if inherited_store:
        forbidden.append(Path(inherited_store).expanduser().absolute())
    for blocked in forbidden:
        try:
            same = os.path.samestat(metadata, blocked.stat())
        except FileNotFoundError:
            continue
        if same:
            raise ValueError(
                "sops_file must be distinct from the Studio and inherited stores"
            )
    return store


# A launchd caller passes a bare PATH; these match ~/.zshenv, so sops and mise's tools resolve.
TOOL_DIRS = (
    "/opt/bin",
    "/usr/local/share/mise/shims",
    "/opt/homebrew/bin",
    "/opt/homebrew/sbin",
    "/usr/bin",
    "/bin",
    "/usr/sbin",
    "/sbin",
)


def fleet_path(search_path, ac_bin):
    absolute = (
        entry for entry in search_path.split(os.pathsep) if os.path.isabs(entry)
    )
    return os.pathsep.join(dict.fromkeys((str(ac_bin), *absolute, *TOOL_DIRS)))


def tmux_pane_env(tmux, pane):
    # Pane IDs are scoped to a tmux socket.
    return {"TMUX": tmux, "TMUX_PANE": pane} if tmux and pane else {}


def injection_env(parent, home, store, ac_bin):
    process_keys = (
        "USER",
        "LOGNAME",
        "SHELL",
        "LANG",
        "TERM",
        "TMPDIR",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "BELLHOP_HOOKLINESINKER",
        "BELLHOP_RUNTIME_DIR",
        "CLAUDE_CONFIG_DIR",
        "CODEX_HOME",
        "PI_CODING_AGENT_DIR",
    )
    return {
        **{key: parent[key] for key in process_keys if key in parent},
        **tmux_pane_env(parent.get("TMUX"), parent.get("TMUX_PANE")),
        "HOME": str(home),
        "PATH": fleet_path(parent.get("PATH", os.defpath), ac_bin),
        "SOPS_SECRETS": str(store),
        "AGENT_REQUIRE_SECRETS": "1",
    }
