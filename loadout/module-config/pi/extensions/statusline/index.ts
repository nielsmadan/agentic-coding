import {
  CustomEditor,
  type ExtensionAPI,
  type ExtensionContext,
} from "@earendil-works/pi-coding-agent";
import {
  sliceByColumn,
  stripTerminalSequences,
  truncateToWidth,
  visibleWidth,
} from "@earendil-works/pi-tui";

interface FooterState {
  sandboxed: boolean;
  model: string;
  effort: string;
  contextPercent: number | null | undefined;
  weekly?: WeeklyUsage;
  now: number;
  statuses: ReadonlyMap<string, string>;
}

export interface WeeklyUsage {
  usedPercent: number;
  resetsAt: number;
}

interface UsageWindow {
  used_percent?: unknown;
  limit_window_seconds?: unknown;
  reset_at?: unknown;
}

const WEEK_SECONDS = 7 * 24 * 3600;
const USAGE_URL = "https://chatgpt.com/backend-api/wham/usage";
const USAGE_PROVIDERS = new Set(["openai", "openai-codex"]);
// the `openai` login's token is scoped to api.openai.com, which wham/usage rejects
const USAGE_CREDENTIAL_PROVIDER = "openai-codex";
const USAGE_REFRESH_MS = 60_000;
const USAGE_TIMEOUT_MS = 10_000;

const color = (code: string, text: string): string =>
  `\x1b[${code}m${text}\x1b[0m`;
const plain = (text: string): string =>
  stripTerminalSequences(text).replace(/\s+/gu, " ").trim();
const separator = color("2", " │ ");

export function renderSessionBorder(border: string, name: string): string {
  const rule = stripTerminalSequences(border);
  if (!rule.startsWith("─")) return border;
  const width = visibleWidth(rule);
  const trailingDashes = rule.match(/─+$/u)?.[0].length ?? 0;
  const title = truncateToWidth(
    plain(name).replace(/\p{Cc}/gu, ""),
    Math.min(trailingDashes - 4, Math.floor(width / 2)),
    "…",
  );
  if (!title) return border;
  const prefix = truncateToWidth(border, width - visibleWidth(title) - 3, "");
  const end = sliceByColumn(border, width - 1, 1);
  return `${prefix} ${color("2", title)} ${end}`;
}

function contextSegment(percent: FooterState["contextPercent"]): string {
  if (percent == null || !Number.isFinite(percent))
    return `🧠 ${color("2", "?")}`;
  const pct = Math.max(0, Math.floor(percent));
  const filled = Math.min(10, Math.floor(pct / 10));
  const shade = pct >= 90 ? 167 : pct >= 70 ? 173 : pct >= 45 ? 179 : 108;
  return `🧠 ${color(`38;5;${shade}`, "▓".repeat(filled))}${color("2", "░".repeat(10 - filled))}${color(`38;5;${shade}`, ` ${pct}%`)}`;
}

export function weeklyUsage(payload: unknown): WeeklyUsage | undefined {
  const limit = (
    payload as {
      rate_limit?: {
        primary_window?: UsageWindow | null;
        secondary_window?: UsageWindow | null;
      } | null;
    } | null
  )?.rate_limit;
  const window = [limit?.primary_window, limit?.secondary_window].find(
    (candidate) => candidate?.limit_window_seconds === WEEK_SECONDS,
  );
  const used = window?.used_percent;
  const resetsAt = window?.reset_at;
  if (typeof used !== "number" || used < 0 || used > 100) return undefined;
  if (typeof resetsAt !== "number" || !Number.isFinite(resetsAt))
    return undefined;
  return { usedPercent: used, resetsAt };
}

export function chatgptAccountId(token: string): string | undefined {
  try {
    const claims = JSON.parse(
      Buffer.from(token.split(".")[1] ?? "", "base64url").toString(),
    );
    const id = claims?.["https://api.openai.com/auth"]?.chatgpt_account_id;
    return typeof id === "string" ? id : undefined;
  } catch {
    return undefined;
  }
}

// a usage day starts at 05:00 local time, as in Claude's weekly-usage.jq
function workday(seconds: number): number {
  const date = new Date((seconds - 5 * 3600) * 1000);
  return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 1000;
}

const roundHalfAway = (value: number): number =>
  Math.sign(value) * Math.round(Math.abs(value));

export function todayLeft(usage: WeeklyUsage, now: number): number {
  const day =
    Math.floor(
      (workday(now) - workday(usage.resetsAt - WEEK_SECONDS)) / 86400,
    ) + 1;
  return roundHalfAway(
    (Math.min(7, Math.max(1, day)) * 100) / 7 - usage.usedPercent,
  );
}

function formatLeft(seconds: number): string {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days}d${hours}h`;
  if (hours > 0) return `${hours}h${String(minutes).padStart(2, "0")}m`;
  return `${minutes}m`;
}

function weeklySegment(usage: WeeklyUsage, now: number): string {
  const today = todayLeft(usage, now);
  const shade =
    today >= 0 ? "32" : today >= -Math.floor(100 / 7) ? "33" : "31";
  const todayText =
    today === 0
      ? color("36", "0")
      : color(shade, today > 0 ? `+${today}` : `${today}`);
  const left = formatLeft(Math.max(0, Math.floor(usage.resetsAt - now)));
  return `⏳ ${Math.round(usage.usedPercent)}% ${todayText} ${color("37", left)}`;
}

async function fetchWeeklyUsage(
  token: string,
  signal: AbortSignal,
): Promise<WeeklyUsage | undefined> {
  const accountId = chatgptAccountId(token);
  const response = await fetch(USAGE_URL, {
    headers: {
      Authorization: `Bearer ${token}`,
      originator: "pi",
      ...(accountId ? { "chatgpt-account-id": accountId } : {}),
    },
    signal,
  });
  return response.ok ? weeklyUsage(await response.json()) : undefined;
}

export function renderFooter(width: number, state: FooterState): string[] {
  if (width <= 0) return [];
  const model = plain(state.model)
    .replace(/^claude-/i, "")
    .toLowerCase()
    .replaceAll(" ", "");
  const effort = plain(state.effort);
  const segments = [
    {
      priority: 100,
      text: `PI ${color(state.sandboxed ? "32" : "31", state.sandboxed ? "🔒" : "🥩")}`,
    },
    {
      priority: 60,
      text:
        color("33", `🤖 ${model}`) + (effort ? ` ${color("35", effort)}` : ""),
    },
    { priority: 80, text: contextSegment(state.contextPercent) },
    ...(state.weekly
      ? [{ priority: 70, text: weeklySegment(state.weekly, state.now) }]
      : []),
    ...Array.from(state.statuses)
      .filter(([key, text]) => key !== "nono" && plain(text))
      .map(([, text]) => ({ priority: 40, text: plain(text) })),
  ];
  while (
    visibleWidth(segments.map(({ text }) => text).join(separator)) > width &&
    segments.length > 1
  ) {
    const lowest = Math.min(...segments.map(({ priority }) => priority));
    segments.splice(
      segments.findLastIndex(({ priority }) => priority === lowest),
      1,
    );
  }
  return [
    truncateToWidth(
      segments.map(({ text }) => text).join(separator),
      width,
      "",
    ),
  ];
}

export default function (pi: ExtensionAPI) {
  const sandboxed = Boolean(
    process.env.AGENT_SANDBOX || process.env.NONO_CAP_FILE,
  );
  let requestRender: (() => void) | undefined;
  let weekly: WeeklyUsage | undefined;
  let lastUsageFetch = 0;
  const refreshUsage = async (ctx: ExtensionContext, force: boolean) => {
    const model = ctx.model;
    if (
      !ctx.hasUI ||
      !model ||
      !USAGE_PROVIDERS.has(model.provider) ||
      !ctx.modelRegistry.isUsingOAuth(model)
    ) {
      weekly = undefined;
      requestRender?.();
      return;
    }
    if (!force && Date.now() - lastUsageFetch < USAGE_REFRESH_MS) return;
    lastUsageFetch = Date.now();
    // best effort: the endpoint is undocumented, so a failure keeps the last reading
    const fetched = await ctx.modelRegistry
      .getApiKeyForProvider(USAGE_CREDENTIAL_PROVIDER)
      .then((token) =>
        token
          ? fetchWeeklyUsage(token, AbortSignal.timeout(USAGE_TIMEOUT_MS))
          : undefined,
      )
      .catch(() => undefined);
    if (!USAGE_PROVIDERS.has(ctx.model?.provider ?? "")) return;
    weekly = fetched ?? weekly;
    requestRender?.();
  };
  const install = (ctx: ExtensionContext) => {
    if (!ctx.hasUI) return;
    ctx.ui.setFooter((tui, _theme, footerData) => {
      requestRender = () => tui.requestRender();
      return {
        invalidate() {},
        dispose() {
          requestRender = undefined;
        },
        render: (width: number) =>
          renderFooter(width, {
            sandboxed,
            model: ctx.model?.id ?? "unknown",
            effort: pi.getThinkingLevel(),
            contextPercent: ctx.getContextUsage()?.percent,
            weekly,
            now: Date.now() / 1000,
            statuses: footerData.getExtensionStatuses(),
          }),
      };
    });
  };
  pi.on("session_start", (_event, ctx) => {
    install(ctx);
    void refreshUsage(ctx, true);
    if (ctx.mode !== "tui") return;
    const previousEditor = ctx.ui.getEditorComponent();
    ctx.ui.setEditorComponent((tui, theme, keybindings) => {
      const editor =
        previousEditor?.(tui, theme, keybindings) ??
        new CustomEditor(tui, theme, keybindings, { embedWorkingStatus: true });
      const render = editor.render.bind(editor);
      editor.render = (width) => {
        const lines = render(width);
        const name = pi.getSessionName();
        if (!name) return lines;
        return lines.map((line, index) =>
          index === 0 ? renderSessionBorder(line, name) : line,
        );
      };
      return editor;
    });
  });
  pi.on("session_tree", (_event, ctx) => install(ctx));
  pi.on("model_select", (_event, ctx) => {
    requestRender?.();
    void refreshUsage(ctx, true);
  });
  pi.on("turn_end", (_event, ctx) => {
    void refreshUsage(ctx, false);
  });
  pi.on("thinking_level_select", () => requestRender?.());
}
