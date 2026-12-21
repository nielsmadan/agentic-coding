import { execFile } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";

const AUTOJOIN_BIN = join(homedir(), ".local", "bin", "callboard-autojoin");
// The script waits up to 6 s for bellhop to place the session, then gives its joins 10 s.
const AUTOJOIN_TIMEOUT_MS = 25000;
const JOINED_CHANNEL = "callboard:joined";

interface SessionStartContext {
  hasUI: boolean;
  cwd: string;
  ui: { notify(message: string, type?: "info" | "warning" | "error"): void };
}

interface BeforeAgentStartEvent {
  systemPromptOptions: { sections?: Record<string, string> };
}

interface PiApi {
  on(event: "session_start", handler: (event: unknown, ctx: SessionStartContext) => void): void;
  on(event: "before_agent_start", handler: (event: BeforeAgentStartEvent) => Promise<void>): void;
  events: { emit(channel: string, data: unknown): void };
}

function autojoin(cwd: string): Promise<string | undefined> {
  return new Promise((resolve) => {
    const child = execFile(AUTOJOIN_BIN, { cwd, timeout: AUTOJOIN_TIMEOUT_MS }, (error, stdout) => {
      resolve(error ? undefined : stdout.trim() || undefined);
    });
    child.stdin?.end(JSON.stringify({ cwd }));
  });
}

export default function (pi: PiApi) {
  let note: Promise<string | undefined> = Promise.resolve(undefined);

  pi.on("session_start", (_event, ctx) => {
    // Subagents and print runs have no UI and are not bellhop sessions.
    if (!ctx.hasUI) return;
    note = autojoin(ctx.cwd).then((text) => {
      if (text) {
        ctx.ui.notify(text, "info");
        pi.events.emit(JOINED_CHANNEL, text);
      }
      return text;
    });
  });

  pi.on("before_agent_start", async (event) => {
    const text = await note;
    if (!text) return;
    (event.systemPromptOptions.sections ??= {})["callboard"] = text;
  });
}
