"""Offline contracts for the staging/prod split (324-2); no OpenTofu, no AWS."""
from pathlib import Path
import re
import unittest


INFRA = Path(__file__).resolve().parents[1]
MODULE = INFRA / "modules/tictactest"
ENVS = ("staging", "prod")
ROOTS = {env: INFRA / "envs" / env for env in ENVS}

MANAGED = {
    ("aws_key_pair", "ssh"),
    ("aws_security_group", "ssh"),
    ("aws_instance", "server"),
    ("aws_eip", "server"),
    ("aws_eip_association", "server"),
}
DATA = {
    ("aws_vpc", "default"),
    ("aws_subnet", "selected"),
    ("aws_ami", "server"),
    ("aws_iam_instance_profile", "lab"),
}
LEGACY_OUTPUTS = {
    "instance_id", "instance_profile_name", "instance_profile_role", "public_ip",
    "elastic_ip_allocation_id", "frontend_url", "console_url", "backend_version_url",
}
LEGACY_SG_DESCRIPTION = "SSH access from the approved administration host only"


def strip_comments(text):
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def body(text, start):
    depth, index = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        index += 1
    return text[start:index - 1]


def top_blocks(text):
    """(type, labels, body) for every top-level block of a tofu-fmt formatted file."""
    text = strip_comments(text)
    blocks, end = [], 0
    for match in re.finditer(r'(?m)^(\w+)((?:[ \t]+"[^"]*")*)[ \t]*\{', text):
        if match.start() < end:
            continue
        content = body(text, match.end())
        end = match.end() + len(content) + 1
        blocks.append((match.group(1), tuple(re.findall(r'"([^"]*)"', match.group(2))), content))
    return blocks


def config(directory):
    return [block for path in sorted(directory.glob("*.tf")) for block in top_blocks(path.read_text())]


def find(blocks, kind, *labels):
    found = [b for k, l, b in blocks if k == kind and l == labels]
    assert len(found) == 1, (kind, labels, len(found))
    return found[0]


def nested(text, header):
    match = re.search(header + r"\s*\{", text)
    assert match is not None, header
    return body(text, match.end())


def tfvars_keys(path):
    return {m for m in re.findall(r"(?m)^(\w+)\s*=", strip_comments(path.read_text()))}


class SeparateRootTests(unittest.TestCase):
    def test_each_root_is_self_contained_with_own_provider_and_local_state(self):
        for env, root in ROOTS.items():
            with self.subTest(env=env):
                for name in ("main.tf", "variables.tf", "outputs.tf", "terraform.tfvars.example", ".terraform.lock.hcl"):
                    self.assertTrue((root / name).is_file(), name)
                blocks = config(root)
                kinds = {kind for kind, _, _ in blocks}
                self.assertLessEqual(kinds, {"terraform", "provider", "locals", "module", "variable", "output", "moved"})
                providers = [(l, b) for k, l, b in blocks if k == "provider"]
                self.assertEqual([l for l, _ in providers], [("aws",)])
                self.assertNotRegex(providers[0][1], r"\balias\b")
                self.assertRegex(providers[0][1], r"region\s*=\s*var\.aws_region\s")
                terraform = find(blocks, "terraform")
                # No backend/cloud block: default local backend, terraform.tfstate per root directory.
                self.assertNotRegex(terraform, r"\b(backend|cloud)\b")
                self.assertRegex(terraform, r'source\s*=\s*"hashicorp/aws"')
                self.assertRegex(terraform, r'version\s*=\s*"~> 6\.0"')
                self.assertRegex(find(blocks, "locals"), r'environment\s*=\s*"' + env + '"')
                module = find(blocks, "module", "tictactest")
                self.assertRegex(module, r'source\s*=\s*"\.\./\.\./modules/tictactest"')
                self.assertRegex(module, r"environment\s*=\s*local\.environment\s")
                self.assertEqual(len([k for k, _, _ in blocks if k == "module"]), 1)
                text = "\n".join(p.read_text() for p in root.glob("*.tf"))
                other = next(e for e in ENVS if e != env)
                self.assertNotIn("envs/" + other, text)
                self.assertNotIn("terraform_remote_state", text)
                self.assertIn("tofu -chdir=infra/envs/" + env, (root / "main.tf").read_text())

    def test_roots_share_the_pinned_provider_lock(self):
        locks = {env: (root / ".terraform.lock.hcl").read_text() for env, root in ROOTS.items()}
        self.assertEqual(locks["staging"], locks["prod"])
        self.assertIn('version     = "6.73.0"', locks["staging"])
        self.assertIn('constraints = "~> 6.0"', locks["staging"])
        legacy = INFRA / ".terraform.lock.hcl"
        if legacy.exists():
            self.assertEqual(legacy.read_text().strip(), locks["staging"].strip())

    def test_module_declares_no_provider_configuration(self):
        blocks = config(MODULE)
        self.assertNotIn("provider", {k for k, _, _ in blocks})
        self.assertRegex(find(blocks, "terraform"), r'version\s*=\s*"~> 6\.0"')

    def test_retired_root_is_not_an_active_configuration(self):
        blocks = config(INFRA)
        self.assertEqual([(k, l) for k, l, _ in blocks], [("terraform", ())])
        # Unsatisfiable version: init/plan/apply/destroy fail in infra/ instead of planning deletions.
        self.assertRegex(find(blocks, "terraform"), r'^\s*required_version\s*=\s*"< 0\.0\.0"\s*$')
        self.assertTrue((INFRA / "retired-root.tf").is_file())
        for path in INFRA.glob("*.tf"):
            if path.name != "retired-root.tf":
                with self.subTest(file=path.name):
                    self.assertEqual(strip_comments(path.read_text()).strip(), "")
        legacy_example = INFRA / "terraform.tfvars.example"
        if legacy_example.exists():
            self.assertEqual(tfvars_keys(legacy_example), set())

    def test_state_plans_and_tfvars_stay_ignored_in_every_root(self):
        ignored = (INFRA / ".gitignore").read_text().splitlines()
        # Unanchored patterns (no leading slash) also apply in infra/envs/<env>/.
        for pattern in (".terraform/", "*.tfstate", "*.tfstate.*", "*.tfvars", "*.tfplan", "plan.json"):
            self.assertIn(pattern, ignored)


class StagingMigrationTests(unittest.TestCase):
    def test_staging_moves_exactly_the_five_legacy_managed_addresses(self):
        moved = [b for k, _, b in config(ROOTS["staging"]) if k == "moved"]
        pairs = set()
        for item in moved:
            source = re.search(r"from\s*=\s*([\w.]+)", item).group(1)
            target = re.search(r"to\s*=\s*([\w.]+)", item).group(1)
            pairs.add((source, target))
        expected = {(f"{t}.{n}", f"module.tictactest.{t}.{n}") for t, n in MANAGED}
        self.assertEqual(len(moved), 5)
        self.assertEqual(pairs, expected)
        self.assertFalse(any(s.startswith("data.") or ".data." in t for s, t in pairs))

    def test_moved_blocks_exist_only_in_staging(self):
        self.assertFalse([k for k, _, _ in config(ROOTS["prod"]) if k == "moved"])
        self.assertFalse([k for k, _, _ in config(MODULE) if k == "moved"])

    def test_staging_keeps_force_new_attributes(self):
        variables = config(ROOTS["staging"])
        name = find(variables, "variable", "instance_name")
        self.assertRegex(name, r'default\s*=\s*"tictactest-iac"')
        self.assertRegex(find(variables, "variable", "aws_region"), r'default\s*=\s*"us-east-1"')
        self.assertRegex(find(variables, "variable", "availability_zone"), r'default\s*=\s*"us-east-1a"')
        instance_type = find(variables, "variable", "instance_type")
        self.assertRegex(instance_type, r'default\s*=\s*"t3\.micro"')
        self.assertIn('contains(["t2.micro", "t3.micro"], var.instance_type)', instance_type)
        module = find(variables, "module", "tictactest")
        self.assertRegex(module, r"resource_name_prefix\s*=\s*var\.instance_name\s")
        self.assertRegex(module, r"tag_root_volume\s*=\s*true\s")
        main = config(MODULE)
        key = find(main, "resource", "aws_key_pair", "ssh")
        self.assertRegex(key, r'key_name\s*=\s*"\$\{var\.resource_name_prefix\}-ssh"')
        self.assertRegex(key, r"public_key\s*=\s*file\(pathexpand\(var\.ssh_public_key_path\)\)")
        group = find(main, "resource", "aws_security_group", "ssh")
        self.assertRegex(group, r'(?m)^\s*name\s*=\s*"\$\{var\.resource_name_prefix\}-ssh"')
        self.assertRegex(group, r"vpc_id\s*=\s*data\.aws_vpc\.default\.id")
        self.assertRegex(group, r"description\s*=\s*local\.security_group_description\s")
        locals_ = find(top_blocks((MODULE / "main.tf").read_text()), "locals")
        self.assertRegex(
            locals_,
            r'security_group_description\s*=\s*var\.ssh_allowed_cidr\s*==\s*null\s*\?\s*"[^"]+"\s*:\s*"'
            + re.escape(LEGACY_SG_DESCRIPTION) + '"',
        )
        server = find(main, "resource", "aws_instance", "server")
        for expression in (
            r"ami\s*=\s*data\.aws_ami\.server\.id",
            r"instance_type\s*=\s*var\.instance_type",
            r"subnet_id\s*=\s*data\.aws_subnet\.selected\.id",
            r"vpc_security_group_ids\s*=\s*\[aws_security_group\.ssh\.id\]",
            r"key_name\s*=\s*aws_key_pair\.ssh\.key_name",
            r"associate_public_ip_address\s*=\s*true",
            r"volume_size\s*=\s*8\b",
            r'volume_type\s*=\s*"gp3"',
            r"encrypted\s*=\s*true",
            r"delete_on_termination\s*=\s*true",
            r'http_tokens\s*=\s*"required"',
            r'cpu_credits\s*=\s*"standard"',
        ):
            self.assertRegex(server, expression)
        subnet = find(main, "data", "aws_subnet", "selected")
        self.assertRegex(subnet, r"default_for_az\s*=\s*true")
        self.assertRegex(find(main, "data", "aws_vpc", "default"), r"default\s*=\s*true")


class ProdTests(unittest.TestCase):
    def test_prod_has_no_ssh_ingress_but_its_own_key(self):
        blocks = config(ROOTS["prod"])
        variables = {l[0] for k, l, _ in blocks if k == "variable"}
        self.assertEqual(variables, {"aws_region", "availability_zone", "instance_type", "ami_id", "ssh_public_key_path"})
        key = find(blocks, "variable", "ssh_public_key_path")
        self.assertIn('regex("^ssh-ed25519 ", file(pathexpand(var.ssh_public_key_path)))', key)
        module = find(blocks, "module", "tictactest")
        self.assertRegex(module, r"(?m)^\s*ssh_allowed_cidr\s*=\s*null\s*$")
        self.assertRegex(module, r'resource_name_prefix\s*=\s*"tictactest-prod"')
        self.assertRegex(module, r"ssh_public_key_path\s*=\s*var\.ssh_public_key_path\s")
        self.assertNotRegex(strip_comments((ROOTS["prod"] / "main.tf").read_text()), r"\b22\b")
        staging_key = re.search(r'ssh_public_key_path\s*=\s*"([^"]+)"', (ROOTS["staging"] / "terraform.tfvars.example").read_text())
        prod_key = re.search(r'ssh_public_key_path\s*=\s*"([^"]+)"', (ROOTS["prod"] / "terraform.tfvars.example").read_text())
        self.assertNotEqual(staging_key.group(1), prod_key.group(1))
        self.assertTrue(prod_key.group(1).endswith(".pub"))

    def test_prod_instance_size_is_configurable_but_bounded(self):
        instance_type = find(config(ROOTS["prod"]), "variable", "instance_type")
        self.assertRegex(instance_type, r'default\s*=\s*"t3\.micro"')
        allowed = re.search(r"contains\(\[([^\]]+)\],\s*var\.instance_type\)", instance_type).group(1)
        types = set(re.findall(r'"([^"]+)"', allowed))
        self.assertIn("t3.micro", types)
        self.assertGreater(len(types), 1)
        self.assertTrue(all(re.fullmatch(r"t3\.(micro|small|medium)", t) for t in types), types)

    def test_termination_protection_uses_aws_not_lifecycle(self):
        server = find(config(MODULE), "resource", "aws_instance", "server")
        self.assertRegex(server, r"disable_api_termination\s*=\s*var\.disable_api_termination\s")
        self.assertRegex(find(config(ROOTS["prod"]), "module", "tictactest"), r"disable_api_termination\s*=\s*true\s")
        self.assertRegex(find(config(ROOTS["staging"]), "module", "tictactest"), r"disable_api_termination\s*=\s*false\s")
        for path in INFRA.rglob("*.tf"):
            if ".terraform" in path.parts:
                continue
            with self.subTest(file=str(path.relative_to(INFRA))):
                text = strip_comments(path.read_text())
                self.assertNotRegex(text, r"\b(prevent_destroy|lifecycle)\b")


class ModuleResourceTests(unittest.TestCase):
    def test_no_extra_managed_resources_or_data_sources(self):
        blocks = config(MODULE)
        self.assertEqual({l for k, l, _ in blocks if k == "resource"}, MANAGED)
        self.assertEqual(len([k for k, _, _ in blocks if k == "resource"]), len(MANAGED))
        self.assertEqual({l for k, l, _ in blocks if k == "data"}, DATA)
        self.assertNotIn("module", {k for k, _, _ in blocks})
        text = strip_comments("\n".join(p.read_text() for p in MODULE.glob("*.tf")))
        # count/for_each on a resource would change its address; only the dynamic SSH rule iterates.
        self.assertNotRegex(text, r"(?m)^\s*count\s*=")
        self.assertEqual(len(re.findall(r"(?m)^\s*for_each\s*=", text)), 1)
        for root in ROOTS.values():
            self.assertFalse({k for k, _, _ in config(root)} & {"resource", "data"})

    def test_environment_and_name_tags(self):
        blocks = config(MODULE)
        variable = find(blocks, "variable", "environment")
        self.assertIn('contains(["staging", "prod"], var.environment)', variable)
        locals_ = find(top_blocks((MODULE / "main.tf").read_text()), "locals")
        self.assertRegex(locals_, r'(?m)^\s*name\s*=\s*"tictactest-\$\{var\.environment\}"')
        common = nested(locals_, r"common_tags\s*=")
        self.assertRegex(common, r'Project\s*=\s*"TicTacTest"')
        self.assertRegex(common, r"Environment\s*=\s*var\.environment\s")
        names = {
            ("aws_instance", "server"): r"local\.name",
            ("aws_security_group", "ssh"): r'"\$\{local\.name\}-sg"',
            ("aws_eip", "server"): r'"\$\{local\.name\}-eip"',
            ("aws_key_pair", "ssh"): r'"\$\{local\.name\}-ssh"',
        }
        for (kind, name), value in names.items():
            with self.subTest(resource=kind):
                resource = find(blocks, "resource", kind, name)
                self.assertRegex(
                    resource,
                    r"(?m)^  tags = merge\(local\.common_tags, \{\s*Name = " + value + r"\s*\}\)",
                )
        self.assertNotIn("tags", find(blocks, "resource", "aws_eip_association", "server"))
        server = find(blocks, "resource", "aws_instance", "server")
        self.assertNotIn("volume_tags", server)
        disk = nested(server, r"root_block_device")
        self.assertRegex(
            disk,
            r'tags\s*=\s*var\.tag_root_volume\s*\?\s*merge\(local\.common_tags,\s*\{\s*Name\s*=\s*"\$\{local\.name\}-root"\s*\}\)\s*:\s*null',
        )
        # New prod instance gets complete canonical tags including the root disk.
        self.assertRegex(find(config(ROOTS["prod"]), "module", "tictactest"), r"tag_root_volume\s*=\s*true\s")

    def test_user_data_and_disk_identical_for_both_environments(self):
        server = find(config(MODULE), "resource", "aws_instance", "server")
        self.assertRegex(server, r"user_data\s*=\s*local\.bootstrap_user_data\s")
        for root in ROOTS.values():
            module = find(config(root), "module", "tictactest")
            self.assertNotRegex(module, r"user_data|bootstrap|volume_size")


class RootOutputAndExampleTests(unittest.TestCase):
    def test_root_outputs_are_legacy_plus_environment_and_region(self):
        for env, root in ROOTS.items():
            with self.subTest(env=env):
                blocks = config(root)
                outputs = {l[0]: b for k, l, b in blocks if k == "output"}
                self.assertEqual(set(outputs), LEGACY_OUTPUTS | {"environment", "aws_region"})
                self.assertRegex(outputs["environment"], r"value\s*=\s*local\.environment\s")
                self.assertRegex(outputs["aws_region"], r"value\s*=\s*var\.aws_region\s")
                for name in LEGACY_OUTPUTS:
                    self.assertRegex(outputs[name], r"value\s*=\s*module\.tictactest\." + name + r"\s")
        module_outputs = {l[0] for k, l, _ in config(MODULE) if k == "output"}
        self.assertEqual(module_outputs, LEGACY_OUTPUTS)

    def test_sanitized_examples_match_root_variables(self):
        expected = {
            "staging": {"aws_region", "availability_zone", "instance_name", "instance_type",
                        "ami_id", "ssh_public_key_path", "ssh_allowed_cidr"},
            "prod": {"aws_region", "availability_zone", "instance_type", "ami_id", "ssh_public_key_path"},
        }
        amis = set()
        for env, root in ROOTS.items():
            with self.subTest(env=env):
                example = root / "terraform.tfvars.example"
                keys = tfvars_keys(example)
                self.assertEqual(keys, expected[env])
                declared = {l[0] for k, l, _ in config(root) if k == "variable"}
                self.assertEqual(keys, declared)
                text = example.read_text()
                self.assertIn("infra/envs/" + env + "/terraform.tfvars", text)
                self.assertNotRegex(text, r"(?i)(aws_access_key|aws_secret|session_token|BEGIN .*PRIVATE KEY|AKIA[0-9A-Z]{16})")
                amis.add(re.search(r'ami_id\s*=\s*"([^"]+)"', text).group(1))
        self.assertEqual(len(amis), 1, "both environments start from the same verified AMI")
        staging = (ROOTS["staging"] / "terraform.tfvars.example").read_text()
        self.assertIn('ssh_allowed_cidr = "192.0.2.1/32"', staging)  # RFC 5737 documentation address
        self.assertIn('instance_name = "tictactest-iac"', staging)


class LegacyPlanCheckerTests(unittest.TestCase):
    def test_check_plan_is_marked_legacy_and_rejects_module_plans(self):
        text = (INFRA / "tests/check_plan.py").read_text()
        self.assertIn("LEGACY", text)
        self.assertIn('startswith("module.")', text)


if __name__ == "__main__":
    unittest.main()
