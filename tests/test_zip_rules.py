import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deploy"))
import zip_rules  # noqa: E402


class ZipRuleTests(unittest.TestCase):
    def test_every_env_variant_is_secret_except_the_template(self):
        for name in (".env", ".env.local", ".env.bak", ".env.bak2", ".env.bak_20261111", ".env.production", ".ENV.BAK", ".env~"):
            self.assertTrue(zip_rules.should_skip_file(name), name)
        for name in (".env.example", "environment.py", "config.py", "dotenv_helper.py"):
            self.assertFalse(zip_rules.should_skip_file(name), name)

    def test_compiled_and_nested_zips_are_skipped(self):
        for name in ("a.pyc", "a.pyo", "old.zip"):
            self.assertTrue(zip_rules.should_skip_file(name))

    def test_final_check_rejects_a_zip_that_contains_a_secret_anywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.zip"
            with zipfile.ZipFile(bad, "w") as zf:
                zf.writestr("scriptbot/config.py", "x")
                zf.writestr("scriptbot/deploy/.env.bak3", "TOKEN=x")
            with self.assertRaises(SystemExit):
                zip_rules.assert_no_secrets(str(bad))
            self.assertFalse(bad.exists(), "a zip with secrets must not be left behind")
            good = Path(tmp) / "good.zip"
            with zipfile.ZipFile(good, "w") as zf:
                zf.writestr("scriptbot/.env.example", "TOKEN=")
            zip_rules.assert_no_secrets(str(good))


if __name__ == "__main__":
    unittest.main()
