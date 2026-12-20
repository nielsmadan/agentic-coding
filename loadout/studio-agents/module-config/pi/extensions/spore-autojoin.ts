import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

type ClaimReply = {
  schema_version?: number;
  status?: string;
  participant?: { handle?: string; kind?: string; route?: string };
  error?: { code?: string };
};

function notice(content: string) {
  return { message: { customType: "callboard", content: `Callboard: ${content}`, display: true } };
}

async function claim(pi: ExtensionAPI, handle: string, session: string) {
  let code: number;
  let stdout: string;
  try {
    ({ code, stdout } = await pi.exec(
      "callboard", ["join", handle, "--native-session", session, "--json"], { timeout: 8000 },
    ));
  } catch {
    return notice("Automatic registration could not run Callboard. Tell the dispatcher.");
  }
  let reply: ClaimReply | null;
  try {
    reply = JSON.parse(stdout);
  } catch {
    return notice("Automatic registration failed (invalid or missing Callboard reply). Tell the dispatcher.");
  }

  const { participant } = reply ?? {};
  if (
    code === 0 && reply?.schema_version === 1 && reply.status === "ok" &&
    participant?.handle === handle && participant.kind === "agent" && participant.route === session
  ) {
    return notice(`This session joined as \`${handle}\`. Wait for the startup challenge.`);
  }

  const error = reply?.schema_version === 1 && reply.status === "error" ? reply.error?.code : undefined;
  if (code === 2 && error === "usage") {
    return notice("Automatic registration failed because this Callboard CLI rejected --native-session. Tell the dispatcher.");
  }
  const reason = typeof error === "string" && /^[a-z0-9_]{1,64}$/.test(error) ? error : "unverified Callboard reply";
  return notice(`Automatic registration failed (${reason}). Tell the dispatcher.`);
}

export default function (pi: ExtensionAPI) {
  const handle = process.env.AC_PI_SPORE_HANDLE;
  if (!handle) return;
  const expected = process.env.AC_PI_SPORE_SESSION;
  delete process.env.AC_PI_SPORE_HANDLE;
  delete process.env.AC_PI_SPORE_SESSION;

  let startup: boolean | undefined;
  pi.on("session_start", (event) => {
    startup = startup === undefined && event.reason === "startup";
  });
  pi.on("before_agent_start", (_event, ctx) => {
    if (startup !== true) return;
    startup = false;
    const session = ctx.sessionManager.getSessionId();
    if (!expected || session !== expected || handle !== `spore-${expected.replaceAll("-", "")}`) {
      return notice("Automatic registration could not match the assigned Pi session. Tell the dispatcher.");
    }
    return claim(pi, handle, session);
  });
}
