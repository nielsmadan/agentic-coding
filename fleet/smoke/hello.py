import json
import os
import subprocess
import sys

OPERATOR = "smoke-operator"
AGENT = "enki-smoke"
ENV_KEYS = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "LANG",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_STATE_HOME",
    "XDG_DATA_HOME",
    "BELLHOP_RUNTIME_DIR",
    "BELLHOP_HOOKLINESINKER",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CONFIG_DIR",
)


def challenge(nonce):
    return f"Enki smoke {nonce}: please answer the fixed hello."


def answer(nonce):
    return f"Hello from Enki (smoke {nonce})."


def perform(name, nonce, call):
    if name == "ready":
        joined = call("join", AGENT)["participant"]
        if joined["handle"] != AGENT:
            raise ValueError("unexpected Callboard registration")
        return "Registered. Wait for the separate Callboard ping."
    if name != "hello":
        raise ValueError("unknown smoke tool")
    messages = call("history", "@" + OPERATOR)["messages"]
    matches = [
        m for m in messages if m["sender"] == OPERATOR and m["body"] == challenge(nonce)
    ]
    if len(matches) != 1:
        raise ValueError("expected one challenge for this run")
    parent = matches[0]["id"]
    if not any(m["sender"] == AGENT and m["parent_id"] == parent for m in messages):
        call("dm", OPERATOR, answer(nonce), "--reply-to", parent, "--no-ping")
    return "Fixed reply delivered."


def respond(req, nonce, call):
    if "id" not in req:
        return None
    reply = {"jsonrpc": "2.0", "id": req["id"]}
    params = req.get("params", {})
    method = req.get("method")
    if method == "initialize":
        result = {
            "protocolVersion": params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "enki-smoke", "version": "1"},
        }
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": name,
                    "description": desc,
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                }
                for name, desc in (
                    ("ready", "Register this test session on Callboard."),
                    ("hello", "Reply to the operator's fixed test message."),
                )
            ]
        }
    elif method == "tools/call":
        try:
            if params.get("arguments", {}) != {}:
                raise ValueError("the smoke tools take no arguments")
            text = perform(params["name"], nonce, call)
        except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
            result = {
                "isError": True,
                "content": [{"type": "text", "text": f"Smoke tool failed: {exc}"}],
            }
        else:
            result = {"content": [{"type": "text", "text": text}]}
    elif method == "ping":
        result = {}
    else:
        return {**reply, "error": {"code": -32601, "message": "unknown method"}}
    return {**reply, "result": result}


def main(nonce, env):
    child = {k: env[k] for k in ENV_KEYS if k in env}

    def call(*args):
        p = subprocess.run(
            ["callboard", *args, "--json"],
            check=False,
            env=child,
            text=True,
            capture_output=True,
            timeout=12,
        )
        payload = json.loads(p.stdout)
        if p.returncode or payload.get("status") != "ok":
            raise ValueError(
                f"callboard {args[0]}: {payload.get('error', {}).get('code', 'failed')}"
            )
        return payload

    for line in sys.stdin:
        reply = respond(json.loads(line), nonce, call)
        if reply is not None:
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
