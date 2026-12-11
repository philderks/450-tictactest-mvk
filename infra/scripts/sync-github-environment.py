#!/usr/bin/env python3
"""Copy the public target values of one OpenTofu root into its GitHub Environment.

    python3 infra/scripts/sync-github-environment.py staging --account-id 123456789012
    python3 infra/scripts/sync-github-environment.py --environment prod --account-id ... --apply

Source is only the fixed root infra/envs/<environment> of this working tree, read
with `tofu output -json` (state only, no AWS call). Every output is validated:
environment name, region, instance ID, canonical IPv4 and the three URLs derived
from exactly that IPv4. A destroyed root (no outputs) is refused; a renewed root
replaces the old ID/IP/URLs.

AWS_ACCOUNT_ID is never guessed: --account-id is required and compared with an
`aws_account_id` output if the root has one. With --aws-profile the script also
checks read-only (STS, EC2 describe-instances) that the account matches and that
the instance carries the Environment tag and the Elastic IP. Without it, the
staging deploy preflight performs that check before every SSM command; prod has
no deploying job, so use --aws-profile for prod.

Default is a dry run: it reads the GitHub Environment variables and prints the
planned changes. Only --apply writes, through the REST API with `gh api`
(works with gh 2.4, which lacks the variable subcommand): GET each variable, POST missing,
PATCH differing, then GET all again and compare. The script never creates an
Environment, never touches secrets and never writes anything but the variables below.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys

INFRA = Path(__file__).resolve().parents[1]
ENVIRONMENTS = ("staging", "prod")
REPOSITORY = "philderks/450-tictactest-mvk"
# Same names in every environment; all are public, none is a secret.
VARIABLES = (
    "AWS_REGION", "AWS_ACCOUNT_ID", "TICTACTEST_ENVIRONMENT", "TICTACTEST_INSTANCE_ID",
    "TICTACTEST_PUBLIC_IP", "TICTACTEST_FRONTEND_URL", "TICTACTEST_CONSOLE_URL",
    "TICTACTEST_BACKEND_VERSION_URL",
)
REGION = r"[a-z]{2}(?:-[a-z]+)+-[0-9]"
ACCOUNT = r"[0-9]{12}"
INSTANCE = r"i-[0-9a-f]{8,17}"
OWNER_REPO = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]{1,100}"
PROFILE = r"[A-Za-z0-9_.-]{1,64}"


class SyncError(Exception):
    """A bounded failure without raw tool output."""


def repository(value):
    if not re.fullmatch(OWNER_REPO, value) or value.split("/")[1] in (".", ".."):
        raise argparse.ArgumentTypeError("--repo must be OWNER/NAME")
    return value


def account_id(value):
    if not re.fullmatch(ACCOUNT, value):
        raise argparse.ArgumentTypeError("--account-id must be 12 digits")
    return value


def profile(value):
    if not re.fullmatch(PROFILE, value):
        raise argparse.ArgumentTypeError("--aws-profile is malformed")
    return value


def canonical_ipv4(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError:
        raise SyncError("tofu output public_ip is not an IPv4 address") from None
    if (str(address) != value or address.is_unspecified or address.is_loopback
            or address.is_multicast or address.is_link_local):
        raise SyncError("tofu output public_ip is not a canonical public IPv4 address")
    return value


def root_for(environment):
    if environment not in ENVIRONMENTS:
        raise SyncError("environment must be staging or prod")
    root = INFRA / "envs" / environment
    if not (root / "main.tf").is_file():
        raise SyncError("root infra/envs/{} not found in this working tree".format(environment))
    return root


def read_outputs(root, run=subprocess.run):
    try:
        result = run(["tofu", "-chdir=" + str(root), "output", "-json"], stdin=subprocess.DEVNULL,
                     capture_output=True, text=True, timeout=120,
                     env=dict(os.environ, TF_IN_AUTOMATION="1", TF_INPUT="0"))
    except (OSError, subprocess.TimeoutExpired):
        raise SyncError("tofu is not available") from None
    if result.returncode != 0:
        raise SyncError("tofu output failed; is infra/envs/{} initialised?".format(root.name))
    try:
        data = json.loads(result.stdout)
    except ValueError:
        raise SyncError("tofu output -json returned no JSON") from None
    if not isinstance(data, dict):
        raise SyncError("tofu output -json returned no object")
    return data


def desired_variables(outputs, environment, account):
    """Validated GitHub variables from the root outputs, in VARIABLES order."""
    def output(name):
        item = outputs.get(name)
        if not isinstance(item, dict) or item.get("sensitive") or not isinstance(item.get("value"), str):
            raise SyncError("tofu output {} is missing, sensitive or not a string "
                            "(destroyed or not applied root?)".format(name))
        return item["value"]

    if output("environment") != environment:
        raise SyncError("root reports a different environment than requested")
    region = output("aws_region")
    if not re.fullmatch(REGION, region):
        raise SyncError("tofu output aws_region is malformed")
    instance = output("instance_id")
    if not re.fullmatch(INSTANCE, instance):
        raise SyncError("tofu output instance_id is malformed")
    ip = canonical_ipv4(output("public_ip"))
    base = "http://" + ip
    urls = {"frontend_url": base + "/", "console_url": base + "/console/",
            "backend_version_url": base + "/backend-version.txt"}
    for name, expected in urls.items():
        if output(name) != expected:
            raise SyncError("tofu output {} does not belong to public_ip".format(name))
    if not re.fullmatch(ACCOUNT, account or ""):
        raise SyncError("--account-id must be 12 digits")
    if "aws_account_id" in outputs and output("aws_account_id") != account:
        raise SyncError("--account-id differs from the root's aws_account_id output")
    return {
        "AWS_REGION": region,
        "AWS_ACCOUNT_ID": account,
        "TICTACTEST_ENVIRONMENT": environment,
        "TICTACTEST_INSTANCE_ID": instance,
        "TICTACTEST_PUBLIC_IP": ip,
        "TICTACTEST_FRONTEND_URL": urls["frontend_url"],
        "TICTACTEST_CONSOLE_URL": urls["console_url"],
        "TICTACTEST_BACKEND_VERSION_URL": urls["backend_version_url"],
    }


def aws_json(aws_profile, region, *arguments, run=subprocess.run):
    """Read-only AWS CLI call with an explicit profile; ambient credentials are dropped."""
    environment = {key: value for key, value in os.environ.items()
                   if key not in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                                  "AWS_PROFILE", "AWS_DEFAULT_PROFILE", "AWS_DEBUG")}
    environment.update(AWS_PAGER="")
    operation = " ".join(arguments[:2])
    try:
        result = run(["aws", "--profile", aws_profile, *arguments, "--region", region, "--output", "json",
                      "--no-cli-pager"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                     timeout=120, env=environment)
    except (OSError, subprocess.TimeoutExpired):
        raise SyncError("aws {} failed: Unavailable".format(operation)) from None
    if result.returncode != 0:
        match = re.search(r"An error occurred \(([A-Za-z0-9.]+)\)", result.stderr)
        raise SyncError("aws {} failed: {}".format(operation, match.group(1) if match else "Unavailable"))
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise SyncError("aws {} returned no JSON".format(operation)) from None


def check_aws(aws_profile, desired, run=subprocess.run):
    """Optional read-only guard before any GitHub write."""
    region = desired["AWS_REGION"]
    identity = aws_json(aws_profile, region, "sts", "get-caller-identity", run=run)
    if not isinstance(identity, dict) or identity.get("Account") != desired["AWS_ACCOUNT_ID"]:
        raise SyncError("AWS profile belongs to a different account than --account-id")
    data = aws_json(aws_profile, region, "ec2", "describe-instances",
                    "--instance-ids", desired["TICTACTEST_INSTANCE_ID"], run=run)
    try:
        instances = [instance for reservation in data.get("Reservations") or []
                     for instance in reservation.get("Instances") or []]
        if len(instances) != 1 or instances[0].get("InstanceId") != desired["TICTACTEST_INSTANCE_ID"]:
            raise SyncError("EC2 does not report exactly the instance from the root")
        instance = instances[0]
        state = (instance.get("State") or {}).get("Name")
        labels = [tag.get("Value") for tag in instance.get("Tags") or [] if tag.get("Key") == "Environment"]
    except (AttributeError, TypeError):
        raise SyncError("EC2 answer is unusable") from None
    if state not in ("running", "stopped"):
        raise SyncError("instance is neither running nor stopped")
    if labels != [desired["TICTACTEST_ENVIRONMENT"]]:
        raise SyncError("instance tag Environment does not match the root environment")
    if instance.get("PublicIpAddress") != desired["TICTACTEST_PUBLIC_IP"]:
        raise SyncError("instance public IPv4 does not match the root public_ip")
    return state


class GitHub:
    """Environment variables only, through `gh api` and the documented REST paths."""

    def __init__(self, repo, environment, run=subprocess.run):
        if environment not in ENVIRONMENTS:
            raise SyncError("environment must be staging or prod")
        try:
            repo = repository(repo)
        except argparse.ArgumentTypeError:
            raise SyncError("repository must be OWNER/NAME") from None
        self.base = "/repos/{}/environments/{}".format(repo, environment)
        self.environment = environment
        self.run = run

    def api(self, method, path, fields=()):
        arguments = ["gh", "api", path, "--method", method, "-H", "Accept: application/vnd.github+json"]
        for key, value in fields:
            arguments += ["-f", key + "=" + value]
        environment = {k: v for k, v in os.environ.items() if k not in ("GH_DEBUG", "DEBUG")}
        try:
            result = self.run(arguments, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60, env=environment)
        except (OSError, subprocess.TimeoutExpired):
            raise SyncError("gh is not available") from None
        if result.returncode == 0:
            return 200, result.stdout
        match = re.search(r"HTTP ([0-9]{3})", result.stderr or "")
        return (int(match.group(1)) if match else 0), ""

    def require_environment(self):
        status, body = self.api("GET", self.base)
        if status == 404:
            raise SyncError("GitHub Environment {} does not exist; ops creates it (branch rule main), "
                            "this script never does".format(self.environment))
        if status != 200 or _json(body).get("name") != self.environment:
            raise SyncError("cannot read GitHub Environment {} (HTTP {})".format(self.environment, status))

    def get(self, name):
        status, body = self.api("GET", self.base + "/variables/" + name)
        if status == 404:
            return None
        data = _json(body)
        if status != 200 or str(data.get("name", "")).upper() != name or not isinstance(data.get("value"), str):
            raise SyncError("cannot read variable {} (HTTP {})".format(name, status))
        return data["value"]

    def create(self, name, value):
        status, _ = self.api("POST", self.base + "/variables", (("name", name), ("value", value)))
        if status != 200:
            raise SyncError("creating variable {} failed (HTTP {})".format(name, status))

    def update(self, name, value):
        status, _ = self.api("PATCH", self.base + "/variables/" + name, (("name", name), ("value", value)))
        if status != 200:
            raise SyncError("updating variable {} failed (HTTP {})".format(name, status))


def _json(text):
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def plan_changes(current, desired):
    return [(name, "create" if current.get(name) is None else
             "keep" if current[name] == desired[name] else "update") for name in VARIABLES]


def main(argv=None, run=subprocess.run):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", choices=ENVIRONMENTS, help="staging or prod")
    parser.add_argument("--environment", choices=ENVIRONMENTS)
    parser.add_argument("--account-id", type=account_id, required=True,
                        help="expected AWS account of this root (12 digits)")
    parser.add_argument("--repo", type=repository, default=REPOSITORY,
                        help="OWNER/NAME, default " + REPOSITORY)
    parser.add_argument("--aws-profile", type=profile,
                        help="optional read-only AWS check of account, instance tag and Elastic IP")
    parser.add_argument("--apply", action="store_true", help="write the variables (default: dry run)")
    args = parser.parse_args(argv)
    if not args.target and not args.environment:
        parser.error("environment required (positional or --environment)")
    if args.target and args.environment and args.target != args.environment:
        parser.error("positional environment and --environment differ")
    environment = args.target or args.environment
    try:
        desired = desired_variables(read_outputs(root_for(environment), run=run), environment, args.account_id)
        if args.aws_profile:
            state = check_aws(args.aws_profile, desired, run=run)
            print("AWS check: account, instance ({}), Environment tag and Elastic IP match".format(state))
        else:
            print("Note: no AWS check (--aws-profile); staging deploys verify EC2 ID, tag and IP in preflight.")
        github = GitHub(args.repo, environment, run=run)
        github.require_environment()
        current = {name: github.get(name) for name in VARIABLES}
        changes = plan_changes(current, desired)
        print("GitHub Environment {} in {}:".format(environment, args.repo))
        for name, action in changes:
            print("  {:<8} {}={}".format(action, name, desired[name]))
        if not args.apply:
            print("Dry run: nothing written. Re-run with --apply to write.")
            return 0
        for name, action in changes:
            if action == "create":
                github.create(name, desired[name])
            elif action == "update":
                github.update(name, desired[name])
        wrong = [name for name in VARIABLES if github.get(name) != desired[name]]
        if wrong:
            raise SyncError("verification failed for " + ", ".join(wrong))
        print("Verified all {} variables in GitHub Environment {}".format(len(VARIABLES), environment))
    except SyncError as error:
        print("error: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
