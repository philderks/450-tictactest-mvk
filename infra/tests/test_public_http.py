"""Offline contract for the explicitly approved public HTTP frontend."""
from pathlib import Path
import re
import unittest


INFRA = Path(__file__).resolve().parents[1]
MODULE = INFRA / "modules/tictactest"
ROOTS = {env: INFRA / "envs" / env for env in ("staging", "prod")}


def block(text, header):
    """Return the body of the first block whose header matches (brace-balanced)."""
    match = re.search(header + r"\s*\{", text)
    assert match is not None, header
    depth, start = 1, match.end()
    for index in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return text[start:index]
    raise AssertionError("unbalanced block: " + header)


class PublicHTTPConfigTests(unittest.TestCase):
    def test_only_frontend_is_public_and_port_binding_stays_unprivileged(self):
        proxy = (INFRA / "bootstrap/nginx.conf").read_text()
        self.assertIn("listen 0.0.0.0:80;", proxy)
        self.assertIn("listen 127.0.0.1:8080;", proxy)
        self.assertIn("proxy_pass http://127.0.0.1:7681;", proxy)
        unit = (INFRA / "bootstrap/tictactest-web.service").read_text()
        for setting in ("User=tictactest", "NoNewPrivileges=true",
                        "CapabilityBoundingSet=CAP_NET_BIND_SERVICE",
                        "AmbientCapabilities=CAP_NET_BIND_SERVICE"):
            self.assertIn(setting, unit)
        console = (INFRA / "bootstrap/tictactest-console.service").read_text()
        self.assertIn("-i 127.0.0.1 -p 7681", console)
        self.assertIn("CapabilityBoundingSet=\n", console)
        self.assertNotIn("AmbientCapabilities=", console)

        main = (MODULE / "main.tf").read_text()
        group = block(main, r'resource "aws_security_group" "ssh"')
        # Static inline ingress blocks (not the dynamic one): exactly the public HTTP rule.
        static = re.findall(r'(?<!")\bingress\s*\{([^}]+)\}', group)
        self.assertEqual(len(static), 1)
        http = static[0]
        self.assertRegex(http, r"from_port\s*=\s*80\b")
        self.assertRegex(http, r"to_port\s*=\s*80\b")
        self.assertRegex(http, r'protocol\s*=\s*"tcp"')
        self.assertIn('["0.0.0.0/0"]', http)
        # SSH is the only dynamic ingress and only ever uses the validated /32 list.
        self.assertEqual(len(re.findall(r'dynamic\s+"ingress"', group)), 1)
        self.assertEqual(len(re.findall(r'dynamic\s+"', group)), 1)
        ssh = block(group, r'dynamic "ingress"')
        self.assertRegex(ssh, r"for_each\s*=\s*local\.ssh_ingress_cidrs\s")
        content = block(ssh, r"content")
        self.assertRegex(content, r"from_port\s*=\s*22\b")
        self.assertRegex(content, r"to_port\s*=\s*22\b")
        self.assertRegex(content, r'protocol\s*=\s*"tcp"')
        self.assertRegex(content, r"cidr_blocks\s*=\s*\[ingress\.value\]")
        self.assertNotRegex(content, r"ipv6_cidr_blocks|prefix_list_ids|security_groups|self\s*=")
        self.assertRegex(
            main,
            r"ssh_ingress_cidrs\s*=\s*var\.ssh_allowed_cidr\s*==\s*null\s*\?\s*\[\]\s*:\s*\[var\.ssh_allowed_cidr\]",
        )
        # No ingress other than these two; egress stays a static block.
        self.assertEqual(len(re.findall(r"\bingress\b", group)), 3)  # static + dynamic label + ingress.value
        self.assertEqual(len(re.findall(r'(?<!")\begress\s*\{', group)), 1)
        self.assertNotRegex(main, r'resource\s+"aws_(vpc_security_group_ingress_rule|security_group_rule)"')

        # staging keeps the /32 rule; prod has no external SSH ingress at all.
        staging = (ROOTS["staging"] / "main.tf").read_text()
        self.assertRegex(staging, r"ssh_allowed_cidr\s*=\s*var\.ssh_allowed_cidr\s")
        staging_vars = (ROOTS["staging"] / "variables.tf").read_text()
        cidr = block(staging_vars, r'variable "ssh_allowed_cidr"')
        self.assertNotIn("default", cidr)
        self.assertIn('regex("/32$", var.ssh_allowed_cidr)', cidr)
        prod = (ROOTS["prod"] / "main.tf").read_text()
        self.assertRegex(prod, r"(?m)^\s*ssh_allowed_cidr\s*=\s*null\s*$")

        for env, root in ROOTS.items():
            outputs = (root / "outputs.tf").read_text()
            for name in ("frontend_url", "console_url", "backend_version_url"):
                with self.subTest(env=env, output=name):
                    self.assertIn('output "' + name + '"', outputs)


if __name__ == "__main__":
    unittest.main()
