import assert from "node:assert/strict";
import { test } from "node:test";
import register from "../loadout/studio-agents/module-config/pi/extensions/spore-autojoin.ts";

const session = "fc0813c6-0581-4add-a42b-2841da123f04";
const handle = `spore-${session.replaceAll("-", "")}`;
const otherSession = "469f0aad-3969-46d4-b597-90e5ca959024";
const joinArgs = ["join", handle, "--native-session", session, "--json"];

function cliReply(code, reply) {
  return { code, stdout: reply ? JSON.stringify(reply) : "" };
}

function fixture(reply, expected = session, assignedHandle = handle) {
  const handlers = new Map();
  const calls = [];
  if (assignedHandle) process.env.AC_PI_SPORE_HANDLE = assignedHandle;
  process.env.AC_PI_SPORE_SESSION = expected;
  try {
    register({
      on(event, handler) { handlers.set(event, handler); },
      async exec(command, args) {
        calls.push([command, args]);
        return reply;
      },
    });
  } finally {
    delete process.env.AC_PI_SPORE_HANDLE;
    delete process.env.AC_PI_SPORE_SESSION;
  }
  return {
    calls,
    start: (reason) => handlers.get("session_start")?.({ reason }),
    turn: (id) => handlers.get("before_agent_start")?.({}, {
      sessionManager: { getSessionId: () => id },
    }),
  };
}

function success(route = session) {
  return cliReply(0, { schema_version: 1, status: "ok", participant: { handle, kind: "agent", route } });
}

function refusal(code, error) {
  return cliReply(code, { schema_version: 1, status: "error", error: { code: error } });
}

test("the original first turn claims the exact pair and waits for the challenge", async () => {
  const run = fixture(success());
  run.start("startup");
  const result = await run.turn(session);
  assert.match(result.message.content, /joined .*Wait for the startup challenge/);
  await run.turn(session);
  assert.deepEqual(run.calls, [["callboard", joinArgs]]);
});

test("separate hook starts accept the same confirmed pair", async () => {
  const run = fixture(success());
  run.start("startup");
  assert.match((await run.turn(session)).message.content, /joined/);
  const retry = fixture(success());
  retry.start("startup");
  assert.match((await retry.turn(session)).message.content, /joined/);
  assert.deepEqual(retry.calls, run.calls);
});

test("a missing or mismatched native session leaves the handle unclaimed", async () => {
  for (const id of ["", otherSession]) {
    const run = fixture(success());
    run.start("startup");
    assert.match((await run.turn(id)).message.content, /could not match the assigned Pi session/);
    assert.deepEqual(run.calls, []);
  }
});

test("the assigned handle must match the launch UUID", async () => {
  const run = fixture(success(), otherSession);
  run.start("startup");
  assert.match((await run.turn(otherSession)).message.content, /could not match the assigned Pi session/);
  assert.deepEqual(run.calls, []);
});

test("resume, fork, reload, and a later new session cannot claim the handle", async () => {
  for (const reason of ["new", "resume", "fork", "reload", "startup"]) {
    const run = fixture(success());
    run.start("startup");
    run.start(reason);
    await run.turn(session);
    assert.deepEqual(run.calls, []);
  }
});

test("standing Pi sessions have no automatic claim", async () => {
  const run = fixture(success(), session, "");
  run.start("startup");
  await run.turn(session);
  assert.deepEqual(run.calls, []);
});

test("Callboard refusal and old CLI usage errors can only report a diagnostic", async () => {
  for (const [reply, expected] of [
    [refusal(1, "handle_taken"), /handle_taken/],
    [refusal(1, "native_session_unavailable"), /native_session_unavailable/],
    [refusal(2, "invalid_config"), /invalid_config/],
    [refusal(2, "usage"), /CLI rejected --native-session/],
    [success(otherSession), /unverified Callboard reply/],
  ]) {
    const run = fixture(reply);
    run.start("startup");
    assert.match((await run.turn(session)).message.content, expected);
    await run.turn(session);
    assert.deepEqual(run.calls, [["callboard", joinArgs]]);
  }
});
