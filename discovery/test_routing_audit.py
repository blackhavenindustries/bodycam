import contextlib
import csv
import io
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from discovery import routing_audit


class RoutingPolicyTest(unittest.TestCase):
    def test_policy_matches_agent_profiles(self):
        root = Path(__file__).resolve().parents[1]
        for stage, (profile, model, effort) in routing_audit.read_policy(routing_audit.POLICY_PATH).items():
            with self.subTest(stage=stage):
                if profile == "tool":
                    self.assertEqual((model, effort), ("none", "none"))
                    continue
                with (root / ".codex" / "agents" / f"{profile}.toml").open("rb") as stream:
                    agent = tomllib.load(stream)
                self.assertEqual((profile, model, effort), (
                    agent["name"], agent["model"], agent["model_reasoning_effort"],
                ))

    def test_template_header_matches_audit_schema(self):
        template = Path(__file__).with_name("routing-audit-template.csv")
        with template.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(tuple(next(csv.reader(stream))), routing_audit.AUDIT_FIELDS)


class RoutingAuditTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.policy = root / "routing.csv"
        self.audit = root / "audit.csv"
        self.write_csv(self.policy, routing_audit.POLICY_FIELDS, [
            ("drafting", "bodycam_sol_low", "gpt-6.2-sol", "low"),
            ("independent-review", "bodycam_astra_low", "gpt-6.3-astra", "low"),
            ("exceptional-conflicts", "bodycam_astra_medium", "gpt-6.3-astra", "medium"),
            ("ranking", "tool", "none", "none"),
        ])

    @staticmethod
    def write_csv(path, fields, rows):
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            writer.writerows(rows)

    def run_audit(self, *rows):
        self.write_csv(self.audit, routing_audit.AUDIT_FIELDS, rows)
        output = io.StringIO()
        with patch.object(routing_audit, "POLICY_PATH", self.policy):
            with contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
                result = routing_audit.main([str(self.audit)])
        return result, output.getvalue()

    def test_partial_run_accepts_exact_tool_route(self):
        result, output = self.run_audit(
            ("ranking", "case-1", "ranking-1", "tool", "none", "none", "completed", "ranked.csv", ""),
        )
        self.assertEqual(result, 0)
        self.assertIn("passed", output)

    def test_detects_mismatched_and_missing_fields(self):
        result, output = self.run_audit(
            ("drafting", "case-1", "draft-1", "bodycam_sol_low", "gpt-6.1-terra", "low", "completed", "", ""),
        )
        self.assertEqual(result, 1)
        self.assertIn("requires model 'gpt-6.2-sol'", output)
        self.assertIn("missing completed assignment fields: evidence", output)

    def test_flags_unknown_stage_and_unverified_or_blocked_work(self):
        result, output = self.run_audit(
            ("unexpected", "case-1", "", "", "", "", "unverified", "", "profile unavailable"),
            ("drafting", "case-2", "", "", "", "", "blocked", "", "missing destination"),
        )
        self.assertEqual(result, 1)
        self.assertIn("unknown stage 'unexpected'", output)
        self.assertIn("is unverified: profile unavailable", output)
        self.assertIn("is blocked: missing destination", output)

    def test_requires_escalation_reason_and_distinct_reviewer(self):
        result, output = self.run_audit(
            ("drafting", "case-1", "Assignment-1", "bodycam_sol_low", "gpt-6.2-sol", "low", "completed", "draft.csv", ""),
            ("independent-review", "case-2", "assignment-1", "bodycam_astra_low", "gpt-6.3-astra", "low", "completed", "review.md", ""),
            ("exceptional-conflicts", "case-1", "escalation-1", "bodycam_astra_medium", "gpt-6.3-astra", "medium", "completed", "review.md", ""),
        )
        self.assertEqual(result, 1)
        self.assertIn("also assigned to drafting", output)
        self.assertIn("requires an escalation reason", output)

    def test_header_only_audit_does_not_pass(self):
        result, output = self.run_audit()
        self.assertEqual(result, 1)
        self.assertIn("no assignments recorded", output)


if __name__ == "__main__":
    unittest.main()
