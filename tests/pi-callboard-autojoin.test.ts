import { expect, test } from "bun:test";
import { chmodSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import callboardAutojoin from "../loadout/module-config/pi/extensions/callboard-autojoin";

const FAKE_NOTE = "Callboard: This session joined callboard as `demo` and joined `group:demo`.";

function createFakeCallboard(note: string) {
  const root = mkdtempSync(join(tmpdir(), "ac-pi-autojoin-"));
  const logPath = join(root, "callboard.log");
  const binPath = join(root, "callboard");
  writeFileSync(
    binPath,
    `#!/usr/bin/env python3
import json, sys
with open(${JSON.stringify(logPath)}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"args": sys.argv[1:], "stdin": sys.stdin.read()}) + "\\n")
print(${JSON.stringify(note)})
`,
  );
  chmodSync(binPath, 0o755);
  return {
    root,
    logPath,
    pathEnv: `${root}:/usr/bin:/bin`,
    cleanup: () => rmSync(root, { recursive: true, force: true }),
  };
}

async function runPiExtension(cwd: string, hasUI: boolean, pathEnv: string) {
  const prevPath = process.env.PATH;
  process.env.PATH = pathEnv;
  try {
    let onSessionStart: ((event: unknown, ctx: any) => void) | undefined;
    let onBeforeAgentStart: ((event: any) => Promise<void>) | undefined;
    const notifications: Array<{ message: string; type?: string }> = [];
    const emitted: Array<{ channel: string; data: unknown }> = [];

    callboardAutojoin({
      on(event: string, handler: any) {
        if (event === "session_start") onSessionStart = handler;
        if (event === "before_agent_start") onBeforeAgentStart = handler;
      },
      events: {
        emit(channel: string, data: unknown) {
          emitted.push({ channel, data });
        },
      },
    });

    onSessionStart?.({}, {
      hasUI,
      cwd,
      ui: {
        notify(message: string, type?: string) {
          notifications.push({ message, type });
        },
      },
    });

    const beforeEvent: { systemPromptOptions: { sections?: Record<string, string> } } = {
      systemPromptOptions: {},
    };
    await onBeforeAgentStart?.(beforeEvent);
    return { notifications, emitted, sections: beforeEvent.systemPromptOptions.sections };
  } finally {
    if (prevPath === undefined) delete process.env.PATH;
    else process.env.PATH = prevPath;
  }
}

test("Pi extension skips non-UI sessions without invoking callboard", async () => {
  const fake = createFakeCallboard(FAKE_NOTE);
  try {
    const result = await runPiExtension(fake.root, false, fake.pathEnv);
    expect(result.notifications).toEqual([]);
    expect(result.emitted).toEqual([]);
    expect(result.sections).toBeUndefined();
    expect(existsSync(fake.logPath)).toBe(false);
  } finally {
    fake.cleanup();
  }
});

test("Pi extension shows the note, emits callboard:joined, and sets the prompt section", async () => {
  const fake = createFakeCallboard(FAKE_NOTE);
  try {
    const result = await runPiExtension(fake.root, true, fake.pathEnv);
    expect(result.notifications).toEqual([{ message: FAKE_NOTE, type: "info" }]);
    expect(result.emitted).toEqual([{ channel: "callboard:joined", data: FAKE_NOTE }]);
    expect(result.sections?.callboard).toBe(FAKE_NOTE);

    const calls = readFileSync(fake.logPath, "utf-8")
      .trim()
      .split("\n")
      .map((line) => JSON.parse(line));
    expect(calls).toEqual([{ args: ["autojoin"], stdin: JSON.stringify({ cwd: fake.root }) }]);
  } finally {
    fake.cleanup();
  }
});
