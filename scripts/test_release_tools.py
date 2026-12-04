import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from check_release import ROOT, validate
from demo import demo_env, port_free, preflight


class ReleaseToolsTest(unittest.TestCase):
    def test_repository_versions_match(self):
        self.assertEqual(validate(), json.loads((ROOT / "release.json").read_text())["version"])

    def test_version_drift_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("release.json", "backend/pyproject.toml", "backend/app/__init__.py",
                         "frontend/package.json", "frontend/package-lock.json"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            manifest = json.loads((root / "release.json").read_text())
            notes = root / manifest["notes"]
            notes.parent.mkdir(parents=True)
            notes.write_text("notes")
            package = root / "frontend/package.json"
            data = json.loads(package.read_text())
            data["version"] = "0.0.0"
            package.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Frontend version mismatch"):
                validate(root)

    def test_demo_env_forces_offline_provider(self):
        with patch.dict(os.environ, {"llm_provider": "local_llm", "LLM_API_KEY": "test-only",
                                     "EMBEDDING_ENABLED": "true", "sandbox_network": "host"}):
            env = demo_env()
        self.assertEqual(env["LLM_PROVIDER"], "scripted")
        self.assertEqual(env["EMBEDDING_ENABLED"], "false")
        self.assertEqual(env["SANDBOX_NETWORK"], "none")
        self.assertNotIn("LLM_API_KEY", env)
        self.assertNotIn("llm_provider", env)
        self.assertNotIn("sandbox_network", env)

    def test_preflight_blocks_missing_tools(self):
        with patch("demo.shutil.which", return_value=None):
            self.assertTrue(any("Docker" in issue for issue in preflight()))

    def test_port_check(self):
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.assertFalse(port_free(sock.getsockname()[1]))


if __name__ == "__main__":
    unittest.main()
