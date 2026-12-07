"""Offline contract for reusing the existing Learner Lab instance profile."""
from pathlib import Path
import unittest


INFRA = Path(__file__).resolve().parents[1]
MODULE = INFRA / "modules/tictactest"
ROOTS = {env: INFRA / "envs" / env for env in ("staging", "prod")}


def tf_sources():
    """All versioned .tf files below infra/, excluding provider caches."""
    return [p for p in INFRA.rglob("*.tf") if ".terraform" not in p.parts]


class InstanceProfileConfigTests(unittest.TestCase):
    def test_existing_lab_profile_is_attached_without_creating_iam_resources(self):
        path = MODULE / "instance-profile.tf"
        self.assertTrue(path.is_file(), "The existing LabInstanceProfile data source is missing")
        profile = path.read_text()
        self.assertIn('data "aws_iam_instance_profile" "lab"', profile)
        self.assertRegex(profile, r'\bname\s*=\s*"LabInstanceProfile"')
        main = (MODULE / "main.tf").read_text()
        self.assertRegex(main, r'\biam_instance_profile\s*=\s*data\.aws_iam_instance_profile\.lab\.name\b')
        sources = tf_sources()
        self.assertTrue(sources)
        for source in sources:
            self.assertNotRegex(source.read_text(), r'resource\s+"aws_iam_', str(source.relative_to(INFRA)))
        # Exactly one declaration of the profile lookup in the whole infra tree.
        declarations = [s for s in sources if 'data "aws_iam_instance_profile"' in s.read_text()]
        self.assertEqual(declarations, [path])
        for name in ("instance_profile_name", "instance_profile_role"):
            self.assertIn('output "' + name + '"', (MODULE / "outputs.tf").read_text())
            for env, root in ROOTS.items():
                with self.subTest(env=env, output=name):
                    self.assertIn('output "' + name + '"', (root / "outputs.tf").read_text())


if __name__ == "__main__":
    unittest.main()
