import os
import pwd
import sys
from pathlib import Path


def main(args, parent, home):
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here.parent))
    from launcher_config import configured_store, injection_env

    store = configured_store(home, parent.get("SOPS_SECRETS"))
    if args == ["--check-store"]:
        return
    env = injection_env(parent, home, store, here.parents[1] / "bin")
    argv = [
        "/bin/zsh",
        "-f",
        str(here.parents[1] / "bin/sops-exec"),
        "/usr/bin/env",
        sys.executable,
        "-I",
        "-S",
        str(here / "fleet-claude"),
        *args,
    ]
    os.execve(argv[0], argv, env)


if __name__ == "__main__":
    try:
        main(sys.argv[1:], os.environ, Path(pwd.getpwuid(os.getuid()).pw_dir))
    except (OSError, ValueError) as exc:
        print(f"fleet smoke credential setup: {exc}", file=sys.stderr)
        sys.exit(78)
