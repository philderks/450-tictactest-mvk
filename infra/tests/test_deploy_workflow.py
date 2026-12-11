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

    def test_plan_is_guarded_and_has_no_secrets(self):
        self.assertIn("github.ref == 'refs/heads/main'", PLAN)
        self.assertIn("workflow_run.conclusion == 'success'", PLAN)
        self.assertIn("head_repository.full_name == github.repository", PLAN)
        self.assertIn("startsWith(github.event.workflow_run.head_branch, 'v')", PLAN)
        self.assertNotIn("secrets.", PLAN)
        self.assertNotIn("environment:", PLAN)
        self.assertIn("--expect-commit", PLAN)

    def test_secrets_only_in_environment_job_and_minimal_permissions(self):
        self.assertIn("environment:\n      name: staging\n      url: ${{ vars.TICTACTEST_FRONTEND_URL }}\n", DEPLOY)
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", TEXT)),
                         {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"})
        self.assertEqual(re.findall(r"permissions:\n((?:  .*\n)+)", TEXT), ["  contents: read\n"])

    def test_only_staging_is_deployed(self):
        self.assertEqual(re.findall(r"(?m)^    environment:.*$", TEXT), ["    environment:"])
        self.assertEqual(re.findall(r"(?m)^      name: (\S+)$", TEXT), ["staging"])
        self.assertNotRegex(TEXT, r"learner-lab|environment: *prod|name: *prod|tictactest-prod")
        self.assertNotIn("inputs.environment", TEXT)

    def test_deployments_are_serialized_and_never_cancelled(self):
        self.assertIn("group: tictactest-staging", DEPLOY)
        self.assertIn("cancel-in-progress: false", DEPLOY)
        self.assertIn("if: needs.plan.outputs.components != 'none'", DEPLOY)

    def test_target_binding_variables(self):
        self.assertEqual(set(re.findall(r"vars\.(\w+)", TEXT)), DEPLOY_VARIABLES)
        for name in DEPLOY_VARIABLES - {"TICTACTEST_ENVIRONMENT"}:
            self.assertIn("      {0}: ${{{{ vars.{0} }}}}\n".format(name), DEPLOY)
        self.assertNotIn("REQUIRED_TARGET_BINDING", TEXT)
        self.assertLessEqual(DEPLOY_VARIABLES, set(sync_variables()))

    def test_target_environment_is_literal_staging_not_from_variables(self):
        self.assertEqual(re.findall(r"(?m)^      TICTACTEST_ENVIRONMENT: (.*)$", DEPLOY), ["staging"])
        self.assertEqual(re.findall(r"(?m)^\s+(\w+): \$\{\{ vars\.TICTACTEST_ENVIRONMENT \}\}$", TEXT),
                         ["TICTACTEST_CONFIGURED_ENVIRONMENT"])
        # The guard is its own step without secrets and runs before any step with credentials.
        guard = DEPLOY[DEPLOY.index("- name: Check configured environment"):DEPLOY.index("- name: Checkout main")]
        self.assertNotIn("secrets.", guard)
        self.assertLess(DEPLOY.index("- name: Check configured environment"), DEPLOY.index("secrets."))

    def test_guard_rejects_manipulated_variables_against_fixed_staging(self):
        guard = DEPLOY[DEPLOY.index("- name: Check configured environment"):DEPLOY.index("- name: Checkout main")]
        script = textwrap.dedent(run_scripts(guard)[0])
        fixed = re.search(r"(?m)^      TICTACTEST_ENVIRONMENT: (.*)$", DEPLOY).group(1)
        # Even four variables consistently set to prod cannot change the fixed target.
        for configured, expected in (("staging", 0), ("prod", 1), ("", 1), ("Staging", 1), ("staging ", 1)):
            with self.subTest(configured=configured):
                result = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30,
                                        env={"PATH": "/usr/bin:/bin", "TICTACTEST_ENVIRONMENT": fixed,
                                             "TICTACTEST_CONFIGURED_ENVIRONMENT": configured})
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("::error::", result.stdout)

    def test_no_expression_is_interpolated_into_shell_and_no_infrastructure_command(self):
        for script in run_scripts(TEXT):
            self.assertNotIn("${{", script)
            self.assertNotRegex(script, r"tofu|terraform|gradlew|set -x|printenv")

    def test_tools_come_from_the_workflow_commit_not_from_the_release_tag(self):
        self.assertEqual(re.findall(r"ref: (.*)", TEXT), ["${{ github.sha }}"] * 2)
        self.assertIn('--commit "$GITHUB_SHA"', DEPLOY)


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
