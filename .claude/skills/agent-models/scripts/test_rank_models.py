import contextlib
import io
import json
import unittest
from unittest.mock import patch

import rank_models as rm


def page(records):
    payload = "1:" + json.dumps(records) + "\n"
    return "<script>self.__next_f.push([1," + json.dumps(payload) + "])</script>"


def candidate(identity, effort, score, cost, creator="OpenAI"):
    return {
        "id": identity,
        "release": {"slug": "example-model", "name": "Example Model"},
        "name": f"Example Model ({effort})",
        "modelCreatorName": creator,
        "intelligenceIndex": score,
        "intelligenceIndexCostPerTask": cost,
        "price1mInputTokens": 10,
        "price1mOutputTokens": 50,
    }


class RankModelsTest(unittest.TestCase):
    def test_join_by_record_id_preserves_effort_variants_without_slugs(self):
        low = candidate("low-id", "Low", 30, 0.1)
        maximum = candidate("max-id", "Max", 50, 2)
        detail = {
            **maximum,
            "slug": "example-model",
            "effort": {"slug": "max"},
            "intelligenceIndexCostPerTask": {"cost": {"total": 2.5}},
            "intelligenceIndexOutputTokensPerTask": {"output": 100},
        }
        with patch.object(
            rm, "fetch", side_effect=[page([low, maximum]), page([detail])]
        ):
            models = [rm.flatten(record) for record in rm.aa_models()]
        self.assertEqual(
            [(m["effort"], m["intelligence"], m["cost_per_task"]) for m in models],
            [("low", 30, 0.1), ("max", 50, 2.5)],
        )
        self.assertEqual(
            models[1]["aa_url"], "https://artificialanalysis.ai/models/example-model"
        )

    def test_cost_shapes_produce_the_same_ranking(self):
        for cost in (0.5, {"total": 0.5}, {"cost": {"total": 0.5}}):
            with self.subTest(cost=cost):
                models = [
                    rm.flatten(candidate("a", "High", 40, cost)),
                    rm.flatten(candidate("b", "Max", 39, 0.6)),
                ]
                self.assertEqual(
                    [m["name"] for m in rm.pareto(models)], ["Example Model (High)"]
                )

    def test_missing_payload_is_an_error(self):
        with (
            patch.object(rm, "fetch", return_value="<html>empty</html>"),
            self.assertRaisesRegex(ValueError, "records missing"),
        ):
            rm.aa_models()

    def test_native_ladder_needs_neither_openrouter_nor_its_price_caps(self):
        records = [
            candidate("o", "Max", 50, 3),
            candidate("a", "High", 40, 2, "Anthropic"),
        ]
        output = io.StringIO()
        with (
            patch.object(rm, "aa_models", return_value=records),
            patch.object(rm, "or_index") as index,
            patch("sys.argv", ["rank_models.py", "--ladder", "openai", "--json"]),
            contextlib.redirect_stdout(output),
        ):
            rm.main()
        index.assert_not_called()
        result = json.loads(output.getvalue())
        self.assertEqual(
            [
                (m["creator"], m["effort"], m["cost_per_task"])
                for m in result["candidates"]
            ],
            [("openai", "max", 3)],
        )

    def test_openrouter_still_applies_caps_and_requires_resolution(self):
        model = rm.flatten(candidate("a", "High", 40, 0.5))
        self.assertEqual(
            rm.eligible(model),
            ["over price cap ($2/M in, $10/M out)", "no OpenRouter id"],
        )
        self.assertEqual(
            rm.eligible(
                {
                    **model,
                    "price_in": 1,
                    "price_out": 5,
                    "openrouter_id": "openai/example-model",
                }
            ),
            [],
        )

    def test_resolver_drops_a_creator_prefix_openrouter_omits(self):
        idx = {
            "exact": {"hy4": "tencent/hy4", "hy4flash": "tencent/hy4-flash"},
            "entries": [],
        }
        self.assertEqual(
            [
                rm.resolve({"name": name, "modelCreatorName": "Tencent"}, idx)
                for name in ("Tencent Hy4", "Tencent Hy4 Flash (High)")
            ],
            ["tencent/hy4", "tencent/hy4-flash"],
        )

    def test_equal_cost_keeps_only_the_stronger_model(self):
        models = [
            rm.flatten(candidate("a", "High", 40, 0.5)),
            rm.flatten(candidate("b", "Max", 50, 0.5)),
        ]
        self.assertEqual([m["intelligence"] for m in rm.pareto(models)], [50])

    def test_unscored_ladder_exits_nonzero(self):
        with (
            patch.object(
                rm, "aa_models", return_value=[candidate("a", "High", None, None)]
            ),
            patch("sys.argv", ["rank_models.py", "--ladder", "openai", "--json"]),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            rm.main()
        self.assertEqual(raised.exception.code, 2)


TIERS = """
    anthropic)
      presets=(
        low claude-example-1-5:xhigh
      )
      ;;
    openai)
      presets=(
        mid example-model:high
        max gone-model-6.2:xhigh
      )
      ;;
    google-ai-ultra)
      presets=(
        high gemini-example-4:medium
      )
      ;;
    *) return 1 ;;
"""


def api_record(identity, name, slug, score, cost):
    return {
        "id": identity,
        "name": name,
        "slug": slug,
        "model_creator": {"name": "OpenAI"},
        "evaluations": {"artificial_analysis_intelligence_index": score},
        "artificial_analysis_intelligence_index_cost": {
            "cost_per_task": {"total_cost": cost}
        },
        "pricing": {"price_1m_input_tokens": 8, "price_1m_output_tokens": 40},
    }


class CompareTest(unittest.TestCase):
    def test_parse_tiers_reads_every_lab(self):
        self.assertEqual(
            [
                (t["lab"], t["tier"], t["model"], t["effort"])
                for t in rm.parse_tiers(TIERS)
            ],
            [
                ("anthropic", "low", "claude-example-1-5", "xhigh"),
                ("openai", "mid", "example-model", "high"),
                ("openai", "max", "gone-model-6.2", "xhigh"),
                ("google-ai-ultra", "high", "gemini-example-4", "medium"),
            ],
        )

    def test_shows_tier_picks_and_named_models_only(self):
        models = [
            rm.flatten(candidate("h", "High", 40, 1.0)),
            rm.flatten(candidate("m", "Max", 50, 3.0)),
            {
                **rm.flatten(candidate("n", "Max", 55, 0.5)),
                "name": "New Model 6.3 (Max)",
                "release_slug": "new-model-6-3",
            },
        ]
        rows, missing = rm.compare(models, rm.parse_tiers(TIERS), ["model 6.3"])
        self.assertEqual(
            [(r["name"], r["tiers"], r["dominated_by"]) for r in rows],
            [
                ("New Model 6.3 (Max)", [], None),
                ("Example Model (High)", ["openai:mid"], "New Model 6.3 (Max)"),
            ],
        )
        self.assertEqual(
            [m["model"] for m in missing],
            ["claude-example-1-5", "gone-model-6.2", "gemini-example-4"],
        )

    def test_dropped_leaderboard_records_come_from_the_api(self):
        board = [candidate("kept", "High", 40, 1.0)]
        api = [
            api_record("kept", "Example Model (High)", "example-model-high", 40, 1),
            api_record(
                "gone", "Gone Model 6.2 (Xhigh)", "gone-model-6-2-xhigh", 62, 2.52
            ),
        ]
        models = rm.with_off_leaderboard(board, api)
        self.assertEqual(
            [(m["name"], m.get("off_leaderboard", False)) for m in models],
            [("Example Model (High)", False), ("Gone Model 6.2 (Xhigh)", True)],
        )
        rows, _ = rm.compare(models, rm.parse_tiers(TIERS), [])
        self.assertEqual(
            {r["name"]: r["tiers"] for r in rows}["Gone Model 6.2 (Xhigh)"],
            ["openai:max"],
        )

    def test_compare_reads_the_api_only_with_a_key(self):
        for key, calls in ((None, 0), ("k", 1)):
            with (
                self.subTest(key=key),
                patch.dict(
                    "os.environ", {rm.AA_API_KEY_ENV: key} if key else {}, clear=True
                ),
                patch.object(rm, "aa_models", return_value=[]),
                patch.object(rm, "aa_api_models", return_value=[]) as api,
                patch("builtins.open", unittest.mock.mock_open(read_data=TIERS)),
                patch("sys.argv", ["rank_models.py", "--compare", "x", "--json"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                rm.main()
            self.assertEqual(api.call_count, calls)


if __name__ == "__main__":
    unittest.main()
