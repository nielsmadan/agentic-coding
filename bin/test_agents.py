import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

LOADER = importlib.machinery.SourceFileLoader(
    "agents_command", str(Path(__file__).with_name("agents"))
)
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
agents = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(agents)


def routes_for(lines, provider):
    return next(
        " ".join(line.split())
        for line in lines
        if line.lstrip().startswith(f"{provider} ")
    )


class ProviderUsageTests(unittest.TestCase):
    def test_gateway_and_openrouter_usage_include_configured_models_and_helpers(self):
        pi = {
            "defaultProvider": "vercel-ai-gateway",
            "enabledModels": [
                "vercel-ai-gateway/lab/gateway-model",
                "openrouter/lab/router-model",
            ],
        }
        opencode = {
            "model": "openrouter/lab/coder",
            "provider": {"openrouter": {"models": {"lab/extra-coder": {}}}},
        }
        profiles = [
            {
                "name": "advisor-pi",
                "agent": "pi",
                "options": {"model": "vercel-ai-gateway/lab/advisor"},
            },
            {
                "name": "advisor-opencode",
                "agent": "opencode",
                "options": {"model": "opencode-go/advisor"},
            },
            {
                "name": "cmdgen-opencode",
                "agent": "opencode",
                "options": {"model": "opencode-go/cmdgen"},
            },
        ]
        screening = {"enabled": True, "provider": "openrouter", "model": "lab/screener"}

        lines = agents.provider_usage_lines(
            pi, opencode, "opencode-go/shortcut", profiles, screening
        )

        gateway = routes_for(lines, "Vercel Token Pass")
        self.assertIn("pi (default)", gateway)
        self.assertIn("pi /model (lab/gateway-model)", gateway)
        self.assertIn("advisor-pi", gateway)

        router = routes_for(lines, "OpenRouter")
        self.assertIn("opencode / oc (default)", router)
        self.assertIn("pi /model (lab/router-model)", router)
        self.assertIn("OpenCode model picker (lab/extra-coder)", router)
        self.assertIn("jina-fetch / distill (hosted public extraction)", router)
        self.assertIn("Pi workbench", router)
        self.assertIn("callboard screening (lab/screener)", router)

        go = routes_for(lines, "OpenCode Go")
        self.assertIn("ocs", go)
        self.assertIn("advisor-opencode", go)
        self.assertIn("occli", go)

    def test_profiles_and_shortcuts_follow_provider_changes(self):
        lines = agents.provider_usage_lines(
            {
                "defaultProvider": "openrouter",
                "enabledModels": ["vercel-ai-gateway/lab/gateway-model"],
            },
            {"model": "opencode-go/coder"},
            "openrouter/lab/shortcut",
            [
                {"name": "advisor-pi", "agent": "pi", "options": {}},
                {
                    "name": "advisor-opencode",
                    "agent": "opencode",
                    "options": {"model": "openrouter/lab/advisor"},
                },
                {"name": "cmdgen-opencode", "agent": "opencode", "options": {}},
            ],
            {},
        )

        router = routes_for(lines, "OpenRouter")
        self.assertIn("pi (default)", router)
        self.assertIn("ocs", router)
        self.assertIn("advisor-pi", router)
        self.assertIn("advisor-opencode", router)
        self.assertIn("opencode / oc (default)", routes_for(lines, "OpenCode Go"))
        self.assertIn("occli", routes_for(lines, "OpenCode Go"))
        self.assertEqual(
            routes_for(lines, "Vercel Token Pass"),
            "Vercel Token Pass pi /model (lab/gateway-model)",
        )

    def test_installed_settings_override_merged_pi_source_slices(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "loadout"
            source.mkdir()
            (source / "base.json").write_text(json.dumps({"enabledModels": ["a/b"]}))
            (source / "model.json").write_text(json.dumps({"defaultProvider": "a"}))
            installed = root / "settings.json"

            with patch.object(agents, "ROOT", root):
                self.assertEqual(
                    agents.settings(installed, "base.json", "model.json"),
                    {"enabledModels": ["a/b"], "defaultProvider": "a"},
                )
                installed.write_text(
                    json.dumps({"enabledModels": ["c/d"], "defaultProvider": "c"})
                )
                self.assertEqual(
                    agents.settings(installed, "base.json", "model.json"),
                    {"enabledModels": ["c/d"], "defaultProvider": "c"},
                )


if __name__ == "__main__":
    unittest.main()
