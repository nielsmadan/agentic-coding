#!/usr/bin/env python3
"""Rank Artificial Analysis model/effort pairs by intelligence and cost per task."""

import argparse
import itertools
import json
import os
import re
import sys
import time
import urllib.request

AA_URL = "https://artificialanalysis.ai/leaderboards/models"
AA_DETAIL_URL = "https://artificialanalysis.ai/models"
AA_API_URL = "https://artificialanalysis.ai/api/v2/language/models/free"
AA_API_KEY_ENV = "ARTIFICIAL_ANALYSIS_KEY"
OR_URL = "https://openrouter.ai/api/v1/models"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Never selectable, per standing instruction.
BANNED_CREATORS = {"xai"}
BANNED_NAME_RE = re.compile(r"grok", re.IGNORECASE)

# Eligible, but only win a tier when clearly ahead of the best alternative.
BIG_LABS = {"openai", "anthropic", "google"}

CACHE_TTL = 6 * 3600

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.realpath(__file__)), *[os.pardir] * 4)
)
TIERS_FILE = os.path.join(REPO_ROOT, ".airc.d", "07-model-tiers.zsh")

# USD per 1M tokens; real sessions bill by token, so this caps the coding ladder.
MAX_PRICE_IN = 2.0
MAX_PRICE_OUT = 10.0


def cache_dir():
    d = os.path.join(os.environ.get("TMPDIR", "/tmp"), "agent-models")
    os.makedirs(d, exist_ok=True)
    return d


def fetch(url, name, no_cache=False, ttl=CACHE_TTL, headers=None):
    path = os.path.join(cache_dir(), name)
    if (
        not no_cache
        and os.path.exists(path)
        and time.time() - os.path.getmtime(path) < ttl
    ):
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return body


def rsc_payload(html):
    chunks = re.findall(
        r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', html, re.DOTALL
    )
    out = []
    for c in chunks:
        try:
            out.append(json.loads(c))
        except ValueError:
            pass
    return "".join(out)


def enclosing_object(s, pos):
    depth = 0
    i = pos
    start = None
    while i > 0:
        if s[i] == "}":
            depth += 1
        elif s[i] == "{":
            if depth == 0:
                start = i
                break
            depth -= 1
        i -= 1
    if start is None:
        return None
    depth = 0
    j = start
    instr = False
    esc = False
    while j < len(s):
        ch = s[j]
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
        else:
            if ch == '"':
                instr = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return s[start : j + 1]
        j += 1
    return None


def records(payload, key):
    out = {}
    for m in re.finditer(f'"{key}"', payload):
        blob = enclosing_object(payload, m.start())
        if not blob:
            continue
        try:
            rec = json.loads(blob)
        except ValueError:
            continue
        identity = rec.get("id") or rec.get("slug")
        if identity:
            out.setdefault(identity, rec)
    return out


def aa_models(no_cache=False):
    board = records(
        rsc_payload(fetch(AA_URL, "aa-leaderboard.html", no_cache)), "intelligenceIndex"
    )
    detail = records(
        rsc_payload(fetch(AA_DETAIL_URL, "aa-models.html", no_cache)),
        "intelligenceIndexOutputTokensPerTask",
    )
    if not board or not detail:
        raise ValueError(
            "Artificial Analysis records missing; inspect the cached RSC payloads"
        )
    return [{**rec, **detail.get(identity, {})} for identity, rec in board.items()]


def aa_api_models(key, no_cache=False):
    out, page = [], 1
    while True:
        body = json.loads(
            fetch(
                f"{AA_API_URL}?page={page}",
                f"aa-api-{page}.json",
                no_cache,
                headers={"x-api-key": key},
            )
        )
        out += body["data"]
        if not body["pagination"]["has_more"]:
            return out
        page += 1


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def tokens(s):
    return tuple(sorted(re.findall(r"[a-z0-9]+", (s or "").lower())))


def or_index(no_cache=False):
    data = json.loads(fetch(OR_URL, "openrouter.json", no_cache))["data"]
    exact, entries = {}, []
    for m in data:
        mid = m["id"]
        # ":free" / ":batch" style suffixes are separate SKUs; prefer the bare id.
        if ":" in mid or mid.startswith("~"):
            continue
        name = m.get("name") or ""
        bare = name.split(":", 1)[1] if ":" in name else name
        exact.setdefault(norm(bare), mid)
        exact.setdefault(norm(mid.split("/", 1)[-1]), mid)
        entries.append({"id": mid, "norm": norm(bare), "tokens": tokens(bare)})
    return {"exact": exact, "entries": entries}


def resolve(rec, idx):
    rel = rec.get("release") or {}
    bare = re.sub(r"\s*\([^)]*\)\s*$", "", rec.get("name") or "")
    creator = (rec.get("creator") or {}).get("name") or rec.get("modelCreatorName")
    cands = [
        rel.get("name"),
        bare,
        rec.get("slug"),
        rel.get("slug"),
    ]
    # AA sometimes prefixes the creator ("Tencent Hy4"); OpenRouter names it "Hy4".
    if creator and bare.lower().startswith(creator.lower() + " "):
        cands.append(bare[len(creator) + 1 :])

    for c in cands:
        hit = idx["exact"].get(norm(c))
        if hit:
            return hit

    # Fallback 1: OpenRouter appends a size/variant suffix the AA name omits
    # ("Muse Glimmer" -> "Muse Glimmer 30B"). Only the AA name may be the prefix,
    # never the reverse — otherwise "DeepSeek V4 Pro 0813" would match the 0423
    # build listed as plain "DeepSeek V4 Pro". Must be unambiguous.
    for c in cands:
        n = norm(c)
        if len(n) < 6:
            continue
        hits = {e["id"] for e in idx["entries"] if e["norm"].startswith(n)}
        if len(hits) == 1:
            return hits.pop()

    # Fallback 2: same words, different order ("Claude 4.5 Haiku" vs
    # "Claude Haiku 4.5"). A differing version token still blocks a match.
    for c in cands:
        t = tokens(c)
        if len(t) < 2:
            continue
        hits = {e["id"] for e in idx["entries"] if e["tokens"] == t}
        if len(hits) == 1:
            return hits.pop()

    return None


def cost_per_task(rec):
    v = rec.get("intelligenceIndexCostPerTask")
    if isinstance(v, dict):
        return (v.get("cost") or v).get("total")
    return v


EFFORT_RE = re.compile(r"\b(minimal|low|medium|high|xhigh|max)\b", re.IGNORECASE)


def effort_of(rec):
    slug = (rec.get("effort") or {}).get("slug")
    if slug:
        return slug
    # Leaderboard-only records carry effort in the name: "GPT-6 Sol (low)",
    # "Claude Opus 5 (Adaptive Reasoning, Max Effort)".
    paren = re.search(r"\(([^)]*)\)\s*$", rec.get("name") or "")
    hit = EFFORT_RE.search(paren.group(1)) if paren else None
    return hit.group(1).lower() if hit else None


def flatten(rec, idx=None):
    creator = rec.get("creator") or {}
    return {
        "name": rec.get("name"),
        "release": (rec.get("release") or {}).get("name"),
        "release_slug": (rec.get("release") or {}).get("slug"),
        "creator": creator.get("slug") or norm(rec.get("modelCreatorName")),
        "creator_name": creator.get("name") or rec.get("modelCreatorName"),
        "effort": effort_of(rec),
        "intelligence": rec.get("intelligenceIndex"),
        "cost_per_task": cost_per_task(rec),
        "price_in": rec.get("price1mInputTokens"),
        "price_out": rec.get("price1mOutputTokens"),
        "context": rec.get("contextWindowTokens"),
        "open_weights": rec.get("isOpenWeights"),
        "deprecated": bool(rec.get("deprecated")),
        "aa_url": "https://artificialanalysis.ai/models/" + rec["slug"]
        if rec.get("slug")
        else AA_URL,
        "openrouter_id": resolve(rec, idx) if idx is not None else None,
    }


def flatten_api(rec):
    """A free-API record in flatten()'s shape; its scores are rounded."""
    effort = effort_of(rec)
    slug = rec.get("slug") or ""
    cost = rec.get("artificial_analysis_intelligence_index_cost") or {}
    pricing = rec.get("pricing") or {}
    creator = rec.get("model_creator") or {}
    return {
        "name": rec.get("name"),
        "release": None,
        "release_slug": slug.removesuffix(f"-{effort}") if effort else slug,
        "creator": norm(creator.get("name")),
        "creator_name": creator.get("name"),
        "effort": effort,
        "intelligence": (rec.get("evaluations") or {}).get(
            "artificial_analysis_intelligence_index"
        ),
        "cost_per_task": (cost.get("cost_per_task") or {}).get("total_cost"),
        "price_in": pricing.get("price_1m_input_tokens"),
        "price_out": pricing.get("price_1m_output_tokens"),
        "context": None,
        "open_weights": None,
        "deprecated": False,
        "off_leaderboard": True,
        "aa_url": "https://artificialanalysis.ai/models/" + slug,
        "openrouter_id": None,
    }


def with_off_leaderboard(board, api):
    seen = {r.get("id") for r in board}
    return [flatten(r) for r in board] + [
        flatten_api(r) for r in api if r.get("id") not in seen
    ]


def eligible(m, max_in=MAX_PRICE_IN, max_out=MAX_PRICE_OUT, ladder="openrouter"):
    """Reasons this model cannot be picked, or [] if it can."""
    why = []
    if ladder == "openrouter" and (
        (m["price_in"] or 0) > max_in or (m["price_out"] or 0) > max_out
    ):
        why.append(f"over price cap (${max_in:g}/M in, ${max_out:g}/M out)")
    if m["creator"] in BANNED_CREATORS or BANNED_NAME_RE.search(m["name"] or ""):
        why.append("grok/xai excluded")
    if m["deprecated"]:
        why.append("deprecated")
    if ladder == "openrouter" and not m["openrouter_id"]:
        why.append("no OpenRouter id")
    if not m["intelligence"] or not m["cost_per_task"]:
        why.append("missing intelligence index or cost")
    return why


def pareto(models):
    """Frontier on (cost per task ascending, intelligence index strictly increasing)."""
    front = []
    best = -1.0
    for m in sorted(models, key=lambda x: (x["cost_per_task"], -x["intelligence"])):
        if m["intelligence"] > best:
            front.append(m)
            best = m["intelligence"]
    return front


def marginals(front):
    out = []
    for a, b in itertools.pairwise(front):
        dc = b["cost_per_task"] - a["cost_per_task"]
        da = b["intelligence"] - a["intelligence"]
        out.append((a, b, dc / da if da else float("inf")))
    return out


def num(v, width, places):
    return f"{v:{width}.{places}f}" if v is not None else f"{'-':>{width}}"


def fmt_table(models, front_ids, ladder="openrouter"):
    identity_label = "openrouter id" if ladder == "openrouter" else "AA release"
    hdr = (
        f"{'model':38} {'creator':12} {'eff':5} {'intel':>6} "
        f"{'$/task':>7} {'in$':>6} {'out$':>6} {'ctx':>7}  {identity_label}"
    )
    lines = [hdr, "-" * len(hdr)]
    for m in models:
        mark = "*" if id(m) in front_ids else " "
        ctx = m["context"] or 0
        identity = m["openrouter_id"] if ladder == "openrouter" else m["release_slug"]
        lines.append(
            f"{mark}{str(m['name'])[:36]:37} {str(m['creator'])[:11]:12} "
            f"{str(m['effort'] or '-')[:5]:5} "
            f"{num(m['intelligence'], 6, 1)} {num(m['cost_per_task'], 7, 3)} "
            f"{(m['price_in'] or 0):6.2f} {(m['price_out'] or 0):6.2f} "
            f"{ctx // 1000:6d}k  {identity}"
        )
    return "\n".join(lines)


TIER_LAB_RE = re.compile(r"^\s*(anthropic|openai)\)\s*$")
TIER_ROW_RE = re.compile(r"^\s*(low|mid|high|xhigh|max)\s+([\w.\-]+):(\w+)\s*$")


def parse_tiers(text):
    tiers, lab = [], None
    for line in text.splitlines():
        if hit := TIER_LAB_RE.match(line):
            lab = hit.group(1)
        elif lab and (hit := TIER_ROW_RE.match(line)):
            tier, model, effort = hit.groups()
            tiers.append({"lab": lab, "tier": tier, "model": model, "effort": effort})
    return tiers


def is_tier_pick(m, t):
    return norm(m["release_slug"]) == norm(t["model"]) and m["effort"] == t["effort"]


def matches_pattern(m, pattern):
    wanted = set(tokens(pattern))
    return bool(wanted) and (
        wanted <= set(tokens(m["name"])) or wanted <= set(tokens(m["release_slug"]))
    )


def dominated_by(m, rows):
    if m["intelligence"] is None or m["cost_per_task"] is None:
        return None
    better = [
        o
        for o in rows
        if o is not m
        and o["intelligence"] is not None
        and o["cost_per_task"] is not None
        and o["intelligence"] >= m["intelligence"]
        and o["cost_per_task"] <= m["cost_per_task"]
        and (
            o["intelligence"] > m["intelligence"]
            or o["cost_per_task"] < m["cost_per_task"]
        )
    ]
    return min(better, key=lambda o: o["cost_per_task"])["name"] if better else None


def compare(models, tiers, patterns):
    """In-use tier picks plus every record matching a pattern, strongest first."""
    rows = [
        {
            **m,
            "tiers": [f"{t['lab']}:{t['tier']}" for t in tiers if is_tier_pick(m, t)],
            "matched": any(matches_pattern(m, p) for p in patterns),
        }
        for m in models
    ]
    shown = [r for r in rows if r["tiers"] or r["matched"]]
    shown.sort(key=lambda r: -(r["intelligence"] or 0))
    missing = [t for t in tiers if not any(is_tier_pick(m, t) for m in models)]
    return [{**r, "dominated_by": dominated_by(r, shown)} for r in shown], missing


def fmt_compare(rows):
    hdr = (
        f"{'model':44} {'intel':>6} {'$/task':>8} {'in$':>6} {'out$':>6}  "
        f"{'in use as':16} note"
    )
    lines = [hdr, "-" * len(hdr)]
    for r in rows:
        notes = [f"dominated by {r['dominated_by']}"] if r["dominated_by"] else []
        if r["deprecated"]:
            notes.append("deprecated")
        if r.get("off_leaderboard"):
            notes.append("off the leaderboard; free API, rounded")
        lines.append(
            f"{str(r['name'])[:44]:44} {num(r['intelligence'], 6, 1)} "
            f"{num(r['cost_per_task'], 8, 3)} {num(r['price_in'], 6, 2)} "
            f"{num(r['price_out'], 6, 2)}  {', '.join(r['tiers']) or '-':16} "
            f"{'; '.join(notes)}"
        )
    return "\n".join(lines)


def run_compare(args):
    with open(args.tiers_file, encoding="utf-8") as fh:
        tiers = parse_tiers(fh.read())
    key = os.environ.get(AA_API_KEY_ENV)
    board = aa_models(args.no_cache)
    api = aa_api_models(key, args.no_cache) if key else []
    rows, missing = compare(with_off_leaderboard(board, api), tiers, args.compare)
    if args.json:
        json.dump({"rows": rows, "missing_tiers": missing}, sys.stdout, indent=1)
        print()
        return
    print(fmt_compare(rows))
    for t in missing:
        print(f"\nnot on AA: {t['lab']}:{t['tier']} = {t['model']} at {t['effort']}")
    if missing and not key:
        print(
            f"Set {AA_API_KEY_ENV} to fill picks the leaderboard dropped "
            "from the free API."
        )
    for p in args.compare:
        if not any(matches_pattern(r, p) for r in rows):
            print(f"\nno AA record matches {p!r}")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    ap.add_argument("--no-cache", action="store_true", help="bypass the 6h fetch cache")
    ap.add_argument(
        "--ladder",
        choices=("openrouter", "anthropic", "openai"),
        default="openrouter",
        help="native ladders rank one lab without OpenRouter resolution or token-price caps",
    )
    ap.add_argument(
        "--all", action="store_true", help="include excluded models in the table"
    )
    ap.add_argument(
        "--max-price-in",
        type=float,
        default=MAX_PRICE_IN,
        help="USD per 1M input tokens (default %(default)s)",
    )
    ap.add_argument(
        "--max-price-out",
        type=float,
        default=MAX_PRICE_OUT,
        help="USD per 1M output tokens (default %(default)s)",
    )
    ap.add_argument(
        "--compare",
        nargs="*",
        metavar="MODEL",
        help="show only the session-tier picks, plus every effort of each named model "
        "(words in any order: 'astra 6.3')",
    )
    ap.add_argument(
        "--tiers-file",
        default=TIERS_FILE,
        help="session tier presets to read for --compare (default %(default)s)",
    )
    args = ap.parse_args()

    if args.compare is not None:
        run_compare(args)
        return

    idx = or_index(args.no_cache) if args.ladder == "openrouter" else None
    raw = [flatten(r, idx) for r in aa_models(args.no_cache)]
    if args.ladder != "openrouter":
        raw = [m for m in raw if m["creator"] == args.ladder]
    if not raw:
        ap.error(
            "no models found for this ladder; inspect the cached Artificial Analysis payloads"
        )

    ok, excluded = [], []
    for m in raw:
        why = eligible(m, args.max_price_in, args.max_price_out, args.ladder)
        if why:
            m["excluded_because"] = why
            excluded.append(m)
        else:
            ok.append(m)
    ok.sort(key=lambda m: -m["intelligence"])
    if not ok:
        ap.error("no scored, priced candidates; inspect the data and exclusion rules")

    front = pareto(ok)
    front_ids = {id(m) for m in front}
    marg = marginals(front)

    if args.json:
        json.dump(
            {
                "ladder": args.ladder,
                "candidates": ok,
                "excluded": excluded,
                "frontier": [m["name"] for m in front],
                "frontier_marginal_cost_per_intelligence_point": [
                    {"from": a["name"], "to": b["name"], "usd_per_point": r}
                    for a, b, r in marg
                ],
                "big_labs": sorted(BIG_LABS),
            },
            sys.stdout,
            indent=1,
        )
        print()
        return

    print(f"{len(ok)} selectable models  ({len(excluded)} excluded)")
    print("* = on the cost/intelligence Pareto frontier\n")
    print(fmt_table(ok if not args.all else ok + excluded, front_ids, args.ladder))

    print("\nFrontier, cheapest first — marginal cost per intelligence index point:")
    for a, b, rate in marg:
        print(
            f"  {a['name'][:34]:35} -> {b['name'][:34]:35} "
            f"+{b['intelligence'] - a['intelligence']:5.1f} pts for "
            f"+${b['cost_per_task'] - a['cost_per_task']:.3f}  = ${rate:8.3f}/pt"
        )
    if marg:
        rates = sorted(r for *_, r in marg)
        median = rates[len(rates) // 2]
        cliffs = [(a, b, r) for a, b, r in marg if r > 5 * median]
        if cliffs:
            print(
                "\nCost cliffs (>5x median marginal rate) — flag the premium before selecting:"
            )
            for a, b, r in cliffs:
                print(
                    f"  after {a['name']}: {b['name']} costs ${r:.2f} per extra point"
                )

    if excluded and not args.all:
        unscored = [
            m for m in excluded if not m["intelligence"] or not m["cost_per_task"]
        ]
        print(
            f"\nExcluded ({len(unscored)} more have no index score or cost per task):"
        )
        for m in excluded:
            if m not in unscored:
                print(f"  {str(m['name'])[:44]:45} {', '.join(m['excluded_because'])}")


if __name__ == "__main__":
    main()
