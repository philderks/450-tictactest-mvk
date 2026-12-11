"""Offline contracts for the fixed-address infrastructure slice (no AWS writes)."""
from pathlib import Path
import re
import unittest


INFRA = Path(__file__).resolve().parents[1]
MODULE = INFRA / "modules/tictactest"
ROOTS = {env: INFRA / "envs" / env for env in ("staging", "prod")}


def output_block(text, name):
    # Body ends at the first line that is only "}", so "${...}" interpolations stay inside.
    match = re.search(r'^output "' + name + r'"\s*\{\n(.*?)^\}[ \t]*$', text, re.M | re.S)
    return match.group(1) if match else None


class ElasticIPConfigTests(unittest.TestCase):
    def test_fixed_address_is_associated_with_existing_instance(self):
        path = MODULE / "elastic-ip.tf"
        self.assertTrue(path.is_file(), "The fixed-address configuration is missing")
        text = path.read_text()
        for expression in (
            'resource "aws_eip" "server"',
            'domain = "vpc"',
            'resource "aws_eip_association" "server"',
            'allocation_id       = aws_eip.server.id',
            'instance_id         = aws_instance.server.id',
            'allow_reassociation = false',
        ):
            self.assertIn(expression, text)

    def test_public_ip_output_uses_the_associated_elastic_address(self):
        text = (MODULE / "outputs.tf").read_text()
        block = output_block(text, "public_ip")
        assert block is not None, "The public_ip output is missing"
        self.assertIn("aws_eip.server.public_ip", block)
        self.assertIn("depends_on", block)
        self.assertIn("aws_eip_association.server", block)
        self.assertIn('output "elastic_ip_allocation_id"', text)
        # Every URL output waits for the association, not only public_ip.
        for name in ("frontend_url", "console_url", "backend_version_url"):
            block = output_block(text, name)
            assert block is not None, name
            self.assertRegex(block, r"depends_on\s*=\s*\[aws_eip_association\.server\]")

    def test_each_root_forwards_the_module_address(self):
        for env, root in ROOTS.items():
            with self.subTest(env=env):
                text = (root / "outputs.tf").read_text()
                for name in ("public_ip", "elastic_ip_allocation_id"):
                    self.assertRegex(
                        text,
                        r'output "' + name + r'"\s*\{[^}]*value\s*=\s*module\.tictactest\.' + name + r'\s',
                    )


if __name__ == "__main__":
    unittest.main()
