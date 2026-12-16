"""Static guards for the deployment and environment-check workflows' triggers and secret boundaries."""
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
PLAN, DEPLOY = TEXT.split("\n  deploy:\n")
CHECK = (ROOT / ".github/workflows/check-environment.yml").read_text(encoding="utf-8")
DEPLOY_VARIABLES = {"AWS_REGION", "AWS_ACCOUNT_ID", "TICTACTEST_ENVIRONMENT", "TICTACTEST_INSTANCE_ID",
                    "TICTACTEST_PUBLIC_IP", "TICTACTEST_FRONTEND_URL"}


def sync_variables():
    spec = importlib.util.spec_from_file_location("sync_github_environment",
                                                  ROOT / "infra/scripts/sync-github-environment.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.VARIABLES


def run_scripts(text):
    return re.findall(r"run: \|\n((?:          .*\n|\n)+)", text) + re.findall(r"run: ([^|\n].*)", text)


class DeployWorkflowTests(unittest.TestCase):
    def test_only_release_completion_and_manual_runs_trigger(self):
        block = TEXT[TEXT.index("\non:\n"):TEXT.index("\npermissions:")]
        self.assertEqual(re.findall(r"^  ([a-z_]+):", block, re.M), ["workflow_run", "workflow_dispatch"])
        self.assertIn("workflows: [Release]", block)
        self.assertIn("tag:", block)

    def test_gate_has_no_secrets_and_pins_origin(self):
        for condition in ["github.ref == 'refs/heads/main'", "workflow_run.conclusion == 'success'",
                          "head_repository.full_name == github.repository", "EXPECTED_SHA",
                          "promotion.py gate", "inputs.environment == 'prod'"]:
            self.assertIn(condition, PLAN)
        self.assertNotIn('secrets.', PLAN)
        self.assertNotIn('refs/tags/', PLAN)
        self.assertIn('needs: gate', DEPLOY)
        self.assertEqual(re.findall(r'(?m)^          ref: (.*)$', TEXT), ['${{ github.sha }}', '${{ github.sha }}'])

    def test_environment_and_serialization_share_the_same_validated_target(self):
        self.assertIn('name: ${{ needs.gate.outputs.target }}', DEPLOY)
        self.assertIn('group: tictactest-${{ needs.gate.outputs.target }}', DEPLOY)
        self.assertIn('queue: max', DEPLOY)
        self.assertNotIn('cancel-in-progress: true', DEPLOY)
        self.assertIn('TICTACTEST_ENVIRONMENT: ${{ needs.gate.outputs.target }}', DEPLOY)
        self.assertEqual(set(re.findall(r'vars\.(\w+)', TEXT)), set(sync_variables()))
        self.assertEqual(set(re.findall(r'secrets\.(\w+)', TEXT)),
                         {'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN'})
        self.assertNotIn(': write', TEXT)

    def test_checks_after_deploy_and_report_on_failure(self):
        self.assertLess(DEPLOY.index('promotion.py deploy'), DEPLOY.index('smokeTest'))
        self.assertLess(DEPLOY.index('smokeTest'), DEPLOY.index('environmentTest'))
        self.assertIn('build/reports/tests/environmentTest', DEPLOY)
        self.assertIn('build/test-results/environmentTest', DEPLOY)
        self.assertNotIn('gradlew build', DEPLOY)
        self.assertIn('if: always()', DEPLOY)
        self.assertIn('actions/upload-artifact', DEPLOY)
        for script in run_scripts(TEXT):
            self.assertNotIn('${{', script)
            self.assertNotRegex(script, r'tofu|terraform|set -x|printenv')


class CheckEnvironmentWorkflowTests(unittest.TestCase):
    def test_manual_only_with_fixed_choice(self):
        block = CHECK[CHECK.index("\non:\n"):CHECK.index("\npermissions:")]
        self.assertEqual(re.findall(r"^  ([a-z_]+):", block, re.M), ["workflow_dispatch"])
        self.assertIn("type: choice", block)
        self.assertEqual(re.findall(r"(?m)^          - (\S+)$", block), ["staging", "prod"])

    def test_no_permissions_secrets_checkout_actions_or_matrix(self):
        self.assertIn("\npermissions: {}\n", CHECK)
        self.assertEqual(CHECK.count("permissions:"), 1)
        self.assertNotIn("secrets.", CHECK)
        self.assertNotRegex(CHECK, r"(?m)^\s*-?\s*uses:|matrix|strategy:|checkout|GITHUB_TOKEN|github\.token")
        self.assertNotRegex(CHECK, r"\baws |boto|gh api|curl|tofu")

    def test_environment_is_bound_to_the_choice_on_main(self):
        self.assertIn("github.ref == 'refs/heads/main'", CHECK)
        self.assertIn("(inputs.environment == 'staging' || inputs.environment == 'prod')", CHECK)
        self.assertEqual(re.findall(r"(?m)^    environment: (.*)$", CHECK),
                         ["${{ inputs.environment == 'prod' && 'prod' || 'staging' }}"])
        self.assertIn("SELECTED_ENVIRONMENT: ${{ inputs.environment }}", CHECK)

    def test_reads_exactly_the_synced_variable_names(self):
        names = sync_variables()
        self.assertEqual(len(names), 8)
        self.assertEqual(set(re.findall(r"vars\.(\w+)", CHECK)), set(names))
        for name in names:
            self.assertIn("      {0}: ${{{{ vars.{0} }}}}\n".format(name), CHECK)

    def test_no_expression_in_script(self):
        scripts = run_scripts(CHECK)
        self.assertEqual(len(scripts), 1)
        self.assertNotIn("${{", scripts[0])


class CheckEnvironmentScriptTests(unittest.TestCase):
    GOOD = {"SELECTED_ENVIRONMENT": "staging", "AWS_REGION": "us-east-1", "AWS_ACCOUNT_ID": "123456789012",
            "TICTACTEST_ENVIRONMENT": "staging", "TICTACTEST_INSTANCE_ID": "i-0123456789abcdef0",
            "TICTACTEST_PUBLIC_IP": "192.0.2.1", "TICTACTEST_FRONTEND_URL": "http://192.0.2.1/",
            "TICTACTEST_CONSOLE_URL": "http://192.0.2.1/console/",
            "TICTACTEST_BACKEND_VERSION_URL": "http://192.0.2.1/backend-version.txt"}

    def check(self, **changes):
        code = textwrap.dedent(run_scripts(CHECK)[0])
        environment = {key: value for key, value in dict(self.GOOD, **changes).items() if value is not None}
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, "-I", "-c", code], cwd=temp, capture_output=True,
                                    text=True, timeout=30, env=environment)
        return result.returncode, result.stdout + result.stderr

    def test_valid_values_print_only_public_values(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("TICTACTEST_INSTANCE_ID: i-0123456789abcdef0", out)
        self.assertIn("TICTACTEST_PUBLIC_IP: 192.0.2.1", out)
        self.assertNotIn("123456789012", out)
        code, out = self.check(SELECTED_ENVIRONMENT="prod", TICTACTEST_ENVIRONMENT="prod")
        self.assertEqual(code, 0, out)

    def test_wrong_or_missing_values_fail(self):
        for changes in ({"TICTACTEST_ENVIRONMENT": "prod"}, {"SELECTED_ENVIRONMENT": "dev"},
                        {"TICTACTEST_ENVIRONMENT": None}, {"TICTACTEST_PUBLIC_IP": "198.51.100.7"},
                        {"TICTACTEST_PUBLIC_IP": "192.0.2.01"}, {"TICTACTEST_INSTANCE_ID": "i-xyz"},
                        {"AWS_ACCOUNT_ID": "1234"}, {"AWS_REGION": "us-east-1 x"},
                        {"TICTACTEST_FRONTEND_URL": "http://192.0.2.1:8080/"},
                        {"TICTACTEST_FRONTEND_URL": "http://example.test/"},
                        {"TICTACTEST_CONSOLE_URL": "http://198.51.100.7/console/"},
                        {"TICTACTEST_BACKEND_VERSION_URL": None}):
            with self.subTest(changes=changes):
                code, out = self.check(**changes)
                self.assertEqual(code, 1, out)
                self.assertIn("::error::", out)
                self.assertNotIn("123456789012", out)


if __name__ == "__main__":
    unittest.main()
