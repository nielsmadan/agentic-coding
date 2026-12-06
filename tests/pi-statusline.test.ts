import { expect, test } from "bun:test";
import { stripTerminalSequences, visibleWidth } from "@earendil-works/pi-tui";
import {
  chatgptAccountId,
  renderFooter,
  renderSessionBorder,
  weeklyUsage,
} from "../loadout/module-config/pi/extensions/statusline/index";

const now = Date.UTC(2026, 11, 2, 12) / 1000;
const day = 86400;

const state = {
  sandboxed: true,
  model: "gpt-6-astra",
  effort: "high",
  contextPercent: 5.7,
  now,
  statuses: new Map([["nono", "nono sandbox"]]),
};

test("shows the Pi label, sandbox icon, model and context on one line", () => {
  expect(renderFooter(100, state).map(stripTerminalSequences)).toEqual([
    "PI 🔒 │ 🤖 gpt-6-astra high │ 🧠 ░░░░░░░░░░ 5%",
  ]);
});

test("shows raw mode and keeps other extension statuses inline", () => {
  expect(
    renderFooter(100, {
      ...state,
      sandboxed: false,
      statuses: new Map([["plan-mode", "📝 planning\nstep 2"]]),
    }).map(stripTerminalSequences),
  ).toEqual([
    "PI 🥩 │ 🤖 gpt-6-astra high │ 🧠 ░░░░░░░░░░ 5% │ 📝 planning step 2",
  ]);
});

test("unknown context stays unknown and full context fills the bar", () => {
  expect(
    renderFooter(100, { ...state, contextPercent: null }).map(
      stripTerminalSequences,
    ),
  ).toEqual(["PI 🔒 │ 🤖 gpt-6-astra high │ 🧠 ?"]);
  expect(
    renderFooter(100, { ...state, contextPercent: 100 }).map(
      stripTerminalSequences,
    ),
  ).toEqual(["PI 🔒 │ 🤖 gpt-6-astra high │ 🧠 ▓▓▓▓▓▓▓▓▓▓ 100%"]);
});

test("narrow terminals retain the label, sandbox and context before the model", () => {
  expect(renderFooter(26, state).map(stripTerminalSequences)).toEqual([
    "PI 🔒 │ 🧠 ░░░░░░░░░░ 5%",
  ]);
  expect(renderFooter(5, state).map(stripTerminalSequences)).toEqual(["PI 🔒"]);
  expect(renderFooter(2, state).map(stripTerminalSequences)).toEqual(["PI"]);
  expect(renderFooter(0, state)).toEqual([]);
  for (let width = 1; width <= 120; width++) {
    const lines = renderFooter(width, {
      ...state,
      model: "very-long-model-name-".repeat(20),
      statuses: new Map([["task", "長い状態 ".repeat(20)]]),
    });
    expect(lines).toHaveLength(1);
    expect(visibleWidth(lines[0]!)).toBeLessThanOrEqual(width);
  }
});

test("puts the session name at the right of the divider without clipping the working status", () => {
  const border =
    "\x1b[90m── ⠋ working ── ↑ 3 more ────────────────────────\x1b[0m";
  const line = renderSessionBorder(border, "dgx-setup");

  expect(stripTerminalSequences(line)).toBe(
    "── ⠋ working ── ↑ 3 more ──────────── dgx-setup ─",
  );
  expect(visibleWidth(line)).toBe(visibleWidth(border));
});

test("fits wide characters in a narrow divider", () => {
  const line = renderSessionBorder("────────────", "構成変更");

  expect(stripTerminalSequences(line)).toBe("──── 構成… ─");
  expect(visibleWidth(line)).toBe(12);
});

test("shows the weekly subscription window after the context bar", () => {
  expect(
    renderFooter(100, {
      ...state,
      weekly: { usedPercent: 30, resetsAt: now + 5 * day },
    }).map(stripTerminalSequences),
  ).toEqual([
    "PI 🔒 │ 🤖 gpt-6-astra high │ 🧠 ░░░░░░░░░░ 5% │ ⏳ 30% +13 5d0h",
  ]);
});

test("weekly window shows the day's share left, behind pace and spent", () => {
  const render = (usedPercent: number, resetsAt: number) =>
    stripTerminalSequences(
      renderFooter(100, { ...state, weekly: { usedPercent, resetsAt } })[0]!,
    ).split(" │ ")[3];
  expect(render(60, now + 5 * day)).toBe("⏳ 60% -17 5d0h");
  expect(render(100, now + day)).toBe("⏳ 100% 0 1d0h");
  expect(render(10, now + 90 * 60)).toBe("⏳ 10% +90 1h30m");
  expect(render(10, now + 59)).toBe("⏳ 10% +90 0m");
});

test("weekly window is dropped before the context bar but after the model", () => {
  const weekly = { usedPercent: 30, resetsAt: now + 5 * day };
  expect(
    renderFooter(48, { ...state, weekly }).map(stripTerminalSequences),
  ).toEqual(["PI 🔒 │ 🧠 ░░░░░░░░░░ 5% │ ⏳ 30% +13 5d0h"]);
  expect(
    renderFooter(30, { ...state, weekly }).map(stripTerminalSequences),
  ).toEqual(["PI 🔒 │ 🧠 ░░░░░░░░░░ 5%"]);
});

test("reads the weekly window from the ChatGPT usage payload", () => {
  const window = (seconds: number, used: number) => ({
    used_percent: used,
    limit_window_seconds: seconds,
    reset_after_seconds: 3600,
    reset_at: now + 3600,
  });
  expect(
    weeklyUsage({
      plan_type: "pro",
      rate_limit: {
        allowed: true,
        limit_reached: false,
        primary_window: window(5 * 3600, 80),
        secondary_window: window(7 * day, 12),
      },
    }),
  ).toEqual({ usedPercent: 12, resetsAt: now + 3600 });
  expect(
    weeklyUsage({ rate_limit: { primary_window: window(7 * day, 3) } }),
  ).toEqual({ usedPercent: 3, resetsAt: now + 3600 });
  expect(
    weeklyUsage({ rate_limit: { primary_window: window(5 * 3600, 3) } }),
  ).toBeUndefined();
  expect(
    weeklyUsage({ rate_limit: { secondary_window: window(7 * day, 140) } }),
  ).toBeUndefined();
  expect(weeklyUsage({ rate_limit: null })).toBeUndefined();
});

test("takes the ChatGPT account id from the access token's claims", () => {
  const token = (claims: object) =>
    `h.${Buffer.from(JSON.stringify(claims)).toString("base64url")}.s`;
  expect(
    chatgptAccountId(
      token({
        "https://api.openai.com/auth": { chatgpt_account_id: "acct-1" },
      }),
    ),
  ).toBe("acct-1");
  expect(chatgptAccountId(token({ sub: "user" }))).toBeUndefined();
  expect(chatgptAccountId("not-a-jwt")).toBeUndefined();
});

test("a usage day starts at 05:00 local time", () => {
  const zone = process.env.TZ;
  process.env.TZ = "UTC";
  try {
    const before5am = Date.UTC(2026, 11, 3, 4) / 1000;
    const resetsAt = Date.UTC(2026, 11, 8, 6) / 1000;
    expect(
      stripTerminalSequences(
        renderFooter(100, {
          ...state,
          now: before5am,
          weekly: { usedPercent: 20, resetsAt },
        })[0]!,
      ).split(" │ ")[3],
    ).toBe("⏳ 20% +9 5d2h");
  } finally {
    process.env.TZ = zone;
  }
});
