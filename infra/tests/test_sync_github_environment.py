"""Offline contracts for sync-github-environment.py with fake tofu/aws/gh; no network, no writes."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra/scripts/sync-github-environment.py"
ACCOUNT = "123456789012"
INSTANCE = "i-0123456789abcdef0"
NEW_INSTANCE = "i-0aaaaaaaaaaaaaaaa"
IP = "192.0.2.1"
NEW_IP = "192.0.2.77"
NAMES = ["AWS_REGION", "AWS_ACCOUNT_ID", "TICTACTEST_ENVIRONMENT", "TICTACTEST_INSTANCE_ID",
         "TICTACTEST_PUBLIC_IP", "TICTACTEST_FRONTEND_URL", "TICTACTEST_CONSOLE_URL",
         "TICTACTEST_BACKEND_VERSION_URL"]


def load():
    spec = importlib.util.spec_from_file_location("sync_github_environment", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def outputs(environment="staging", instance=INSTANCE, ip=IP, **overrides):
    values = {"environment": environment, "aws_region": "us-east-1", "instance_id": instance, "public_ip": ip,
              "instance_profile_name": "LabInstanceProfile", "instance_profile_role": "LabRole",
              "elastic_ip_allocation_id": "eipalloc-0123456789abcdef0",
              "frontend_url": "http://" + ip + "/", "console_url": "http://" + ip + "/console/",
              "backend_version_url": "http://" + ip + "/backend-version.txt"}
    values.update(overrides)
    return {name: {"sensitive": False, "type": "string", "value": value}
            for name, value in values.items() if value is not None}


def desired(environment="staging", instance=INSTANCE, ip=IP):
    return {"AWS_REGION": "us-east-1", "AWS_ACCOUNT_ID": ACCOUNT, "TICTACTEST_ENVIRONMENT": environment,
            "TICTACTEST_INSTANCE_ID": instance, "TICTACTEST_PUBLIC_IP": ip,
            "TICTACTEST_FRONTEND_URL": "http://" + ip + "/", "TICTACTEST_CONSOLE_URL": "http://" + ip + "/console/",
            "TICTACTEST_BACKEND_VERSION_URL": "http://" + ip + "/backend-version.txt"}


def described(instance=INSTANCE, environment="staging", ip=IP, state="running"):
    return {"Reservations": [{"Instances": [{
        "InstanceId": instance, "State": {"Name": state}, "PublicIpAddress": ip,
        "Tags": [{"Key": "Environment", "Value": environment}]}]}]}


class Fake:
    """Stands in for subprocess.run: tofu, aws and gh api with an in-memory environment."""

    def __init__(self, tofu=None, variables=None, environment_exists=True, aws=None, ignore_writes=False,
                 environment="staging"):
        self.tofu = outputs() if tofu is None else tofu
        self.variables = dict(variables or {})
        self.environment_exists = environment_exists
        self.aws = aws or {}
        self.ignore_writes = ignore_writes
        self.environment = environment
        self.calls = []

    def __call__(self, arguments, **kwargs):
        arguments = list(arguments)
        self.calls.append(arguments)
        assert kwargs.get("stdin") == subprocess.DEVNULL
        if arguments[0] == "tofu":
            return subprocess.CompletedProcess(arguments, 0, json.dumps(self.tofu), "")
        if arguments[0] == "aws":
            assert "AWS_SECRET_ACCESS_KEY" not in kwargs["env"]
            return subprocess.CompletedProcess(arguments, 0, json.dumps(self.aws[arguments[3] + " " + arguments[4]]), "")
        assert arguments[:2] == ["gh", "api"], arguments
        path, method = arguments[2], arguments[arguments.index("--method") + 1]
        fields = dict(arguments[i + 1].split("=", 1) for i, a in enumerate(arguments) if a == "-f")
        base = "/repos/philderks/450-tictactest-mvk/environments/" + self.environment
        if method == "GET" and path == base:
            if not self.environment_exists:
                return self.missing(arguments)
            return self.ok(arguments, {"name": self.environment})
        if method == "GET" and path.startswith(base + "/variables/"):
            name = path.rsplit("/", 1)[1]
            if name not in self.variables:
                return self.missing(arguments)
            return self.ok(arguments, {"name": name, "value": self.variables[name]})
        if method == "POST" and path == base + "/variables":
            assert fields["name"] not in self.variables
        elif method == "PATCH" and path == base + "/variables/" + fields["name"]:
            assert fields["name"] in self.variables
        else:
            raise AssertionError("unexpected call " + " ".join(arguments))
        if not self.ignore_writes:
            self.variables[fields["name"]] = fields["value"]
        return self.ok(arguments, {})

    @staticmethod
    def ok(arguments, body):
        return subprocess.CompletedProcess(arguments, 0, json.dumps(body), "")

    @staticmethod
    def missing(arguments):
        return subprocess.CompletedProcess(arguments, 1, "", "gh: Not Found (HTTP 404)")

    def writes(self):
        return [c for c in self.calls if c[0] == "gh" and c[c.index("--method") + 1] != "GET"]


def run_main(fake, *arguments):
    m = load()
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = m.main(list(arguments), run=fake)
    return code, out.getvalue(), err.getvalue()


class DesiredVariableTests(unittest.TestCase):
    def test_variable_names_are_fixed_and_shared(self):
        self.assertEqual(list(load().VARIABLES), NAMES)

    def test_valid_root_outputs_map_to_all_variables(self):
        m = load()
        result = m.desired_variables(outputs(), "staging", ACCOUNT)
        self.assertEqual(list(result), NAMES)
        self.assertEqual(result, desired())
        self.assertEqual(m.desired_variables(outputs("prod"), "prod", ACCOUNT)["TICTACTEST_ENVIRONMENT"], "prod")
        self.assertNotIn("eipalloc", json.dumps(result))
        self.assertNotIn("LabInstanceProfile", json.dumps(result))

    def test_wrong_destroyed_or_inconsistent_roots_are_refused(self):
        m = load()
        sensitive = outputs()
        sensitive["public_ip"]["sensitive"] = True
        for name, data, environment, account in (
                ("prod root for staging", outputs("prod"), "staging", ACCOUNT),
                ("destroyed root", {}, "staging", ACCOUNT),
                ("no instance", outputs(instance_id=None), "staging", ACCOUNT),
                ("sensitive", sensitive, "staging", ACCOUNT),
                ("bad ip", outputs(ip="192.0.2.01"), "staging", ACCOUNT),
                ("ipv6", outputs(ip="2001:db8::1"), "staging", ACCOUNT),
                ("old url", outputs(ip=NEW_IP, frontend_url="http://" + IP + "/"), "staging", ACCOUNT),
                ("console host", outputs(console_url="http://example.test/console/"), "staging", ACCOUNT),
                ("port", outputs(frontend_url="http://" + IP + ":8080/"), "staging", ACCOUNT),
                ("region", outputs(aws_region="us-east-1 x"), "staging", ACCOUNT),
                ("instance", outputs(instance_id="i-xyz"), "staging", ACCOUNT),
                ("account", outputs(), "staging", "1234"),
                ("account output", outputs(aws_account_id="999999999999"), "staging", ACCOUNT)):
            with self.subTest(name=name), self.assertRaises(m.SyncError):
                m.desired_variables(data, environment, account)
        self.assertEqual(m.desired_variables(outputs(aws_account_id=ACCOUNT), "staging", ACCOUNT), desired())

    def test_renewed_root_updates_identity_and_keeps_stable_values(self):
        m = load()
        changes = dict(m.plan_changes(desired(), desired(instance=NEW_INSTANCE, ip=NEW_IP)))
        self.assertEqual({n for n, a in changes.items() if a == "update"},
                         {"TICTACTEST_INSTANCE_ID", "TICTACTEST_PUBLIC_IP", "TICTACTEST_FRONTEND_URL",
                          "TICTACTEST_CONSOLE_URL", "TICTACTEST_BACKEND_VERSION_URL"})
        self.assertEqual({n for n, a in changes.items() if a == "keep"},
                         {"AWS_REGION", "AWS_ACCOUNT_ID", "TICTACTEST_ENVIRONMENT"})


class MainTests(unittest.TestCase):
    def test_dry_run_reads_only(self):
        fake = Fake(variables={"AWS_REGION": "us-east-1"})
        code, out, _ = run_main(fake, "staging", "--account-id", ACCOUNT)
        self.assertEqual(code, 0)
        self.assertEqual(fake.writes(), [])
        self.assertIn("Dry run", out)
        tofu = fake.calls[0]
        self.assertEqual(tofu[0], "tofu")
        self.assertEqual(tofu[1], "-chdir=" + str(ROOT / "infra/envs/staging"))
        self.assertEqual(tofu[2:], ["output", "-json"])

    def test_apply_creates_updates_and_verifies(self):
        old = desired()
        fake = Fake(tofu=outputs(instance=NEW_INSTANCE, ip=NEW_IP), variables={
            name: old[name] for name in NAMES[:5]})
        code, out, err = run_main(fake, "--environment", "staging", "--account-id", ACCOUNT, "--apply")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.variables, desired(instance=NEW_INSTANCE, ip=NEW_IP))
        methods = [c[c.index("--method") + 1] for c in fake.writes()]
        self.assertEqual(sorted(methods), ["PATCH", "PATCH", "POST", "POST", "POST"])
        for call in fake.writes():
            self.assertEqual(call.count("-f"), 2)
            self.assertTrue(call[call.index("-f") + 1].startswith("name="))
        self.assertIn("Verified all 8 variables", out)
        last_gets = [c[2].rsplit("/", 1)[1] for c in fake.calls[-8:]]
        self.assertEqual(last_gets, NAMES)

    def test_never_touches_secrets_creates_environments_or_uses_put(self):
        fake = Fake()
        run_main(fake, "staging", "--account-id", ACCOUNT, "--apply")
        for call in fake.calls:
            text = " ".join(call)
            self.assertNotIn("secret", text.lower())
            self.assertNotIn("PUT", call)
            self.assertNotIn("DELETE", call)
        text = SCRIPT.read_text()
        self.assertNotRegex(text, r'"(PUT|DELETE)"|/secrets|gh variable|gh secret')

    def test_missing_environment_is_not_created(self):
        fake = Fake(tofu=outputs("prod"), environment_exists=False, environment="prod")
        code, _, err = run_main(fake, "prod", "--account-id", ACCOUNT, "--apply")
        self.assertEqual(code, 1)
        self.assertIn("does not exist", err)
        self.assertEqual(fake.writes(), [])

    def test_wrong_root_stops_before_github(self):
        fake = Fake(tofu=outputs("prod"))
        code, _, _ = run_main(fake, "staging", "--account-id", ACCOUNT, "--apply")
        self.assertEqual(code, 1)
        self.assertFalse([c for c in fake.calls if c[0] == "gh"])

    def test_failed_verification_is_red(self):
        fake = Fake(ignore_writes=True)
        code, _, err = run_main(fake, "staging", "--account-id", ACCOUNT, "--apply")
        self.assertEqual(code, 1)
        self.assertIn("verification failed", err)

    def test_optional_aws_check_blocks_wrong_instance_before_github(self):
        for name, aws in (
                ("account", {"sts get-caller-identity": {"Account": "999999999999"},
                             "ec2 describe-instances": described()}),
                ("tag", {"sts get-caller-identity": {"Account": ACCOUNT},
                         "ec2 describe-instances": described(environment="prod")}),
                ("eip", {"sts get-caller-identity": {"Account": ACCOUNT},
                         "ec2 describe-instances": described(ip=NEW_IP)})):
            fake = Fake(aws=aws)
            with self.subTest(name=name):
                code, _, _ = run_main(fake, "staging", "--account-id", ACCOUNT, "--aws-profile", "lab", "--apply")
                self.assertEqual(code, 1)
                self.assertFalse([c for c in fake.calls if c[0] == "gh"])
        fake = Fake(aws={"sts get-caller-identity": {"Account": ACCOUNT}, "ec2 describe-instances": described()})
        code, out, _ = run_main(fake, "staging", "--account-id", ACCOUNT, "--aws-profile", "lab")
        self.assertEqual(code, 0)
        self.assertIn("AWS check", out)
        aws_calls = [c for c in fake.calls if c[0] == "aws"]
        self.assertEqual(aws_calls[1][:7], ["aws", "--profile", "lab", "ec2", "describe-instances",
                                             "--instance-ids", INSTANCE])

    def test_arguments_are_strict(self):
        for arguments in ((), ("dev", "--account-id", ACCOUNT), ("staging",), ("staging", "--account-id", "1"),
                          ("staging", "--environment", "prod", "--account-id", ACCOUNT),
                          ("staging", "--account-id", ACCOUNT, "--repo", "o"),
                          ("staging", "--account-id", ACCOUNT, "--repo", "o/r/x"),
                          ("staging", "--account-id", ACCOUNT, "--repo", "o/r;id"),
                          ("staging", "--account-id", ACCOUNT, "--repo", "o/.."),
                          ("staging", "--account-id", ACCOUNT, "--aws-profile", "x y")):
            fake = Fake()
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                with contextlib.redirect_stderr(io.StringIO()):
                    load().main(list(arguments), run=fake)
            self.assertEqual(fake.calls, [])

    def test_explicit_repo_is_used_in_paths(self):
        m = load()
        github = m.GitHub("other-owner/repo.name", "prod", run=Fake())
        self.assertEqual(github.base, "/repos/other-owner/repo.name/environments/prod")
        with self.assertRaises(m.SyncError):
            m.GitHub("o/r", "dev", run=Fake())


if __name__ == "__main__":
    unittest.main()
