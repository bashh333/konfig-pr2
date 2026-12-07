"""Unit tests for configuration parsing and validation."""

from contextlib import redirect_stderr, redirect_stdout
import io
import os
import tempfile
import unittest
from unittest.mock import patch

from src.config import (
    Config,
    ConfigError,
    load_config,
    parse_toml,
    validate_config,
)
from src.main import main


class TestConfig(unittest.TestCase):
    """Test suite for configuration loading, parsing and error handling."""

    def test_valid_config_loading(self):
        """Test loading valid configuration."""
        raw_toml = (
            'package_name = "serde"\n'
            'repo_url = "https://index.crates.io"\n'
            "test_mode = false\n"
            'package_version = "1.0.195"\n'
            "max_depth = 3\n"
        )
        data = parse_toml(raw_toml)
        config = validate_config(data)

        self.assertEqual(config.package_name, "serde")
        self.assertEqual(config.repo_url, "https://index.crates.io")
        self.assertFalse(config.test_mode)
        self.assertEqual(config.package_version, "1.0.195")
        self.assertEqual(config.max_depth, 3)

    def test_valid_config_with_sections(self):
        """Test loading valid configuration structured in sections."""
        raw_toml = (
            "[project]\n"
            'package_name = "tokio"\n'
            'package_version = "1.35.0"\n'
            "[repository]\n"
            'repo_url = "https://crates.io"\n'
            "test_mode = true\n"
            "max_depth = 0\n"
        )
        config = validate_config(parse_toml(raw_toml))
        self.assertEqual(config.package_name, "tokio")
        self.assertTrue(config.test_mode)
        self.assertEqual(config.max_depth, 0)

    def test_missing_file_raises_error(self):
        """Test error handling when configuration file does not exist."""
        with self.assertRaises(ConfigError) as ctx:
            load_config("non_existent_file_path.toml")
        self.assertIn("does not exist", str(ctx.exception))

    def test_invalid_toml_syntax(self):
        """Test error handling on invalid TOML syntax."""
        invalid_content = "this is not valid toml = = ="
        with self.assertRaises(ConfigError):
            parse_toml(invalid_content)

    def test_missing_package_name(self):
        """Test error handling when package_name is missing."""
        data = {
            "repo_url": "https://crates.io",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("package_name", str(ctx.exception))

    def test_empty_package_name(self):
        """Test error handling when package_name is an empty string."""
        data = {
            "package_name": "",
            "repo_url": "https://crates.io",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("package_name", str(ctx.exception))

    def test_invalid_repo_url(self):
        """Test error handling when repo_url is missing or empty."""
        data = {
            "package_name": "serde",
            "repo_url": "",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("repo_url", str(ctx.exception))

    def test_invalid_test_mode_type(self):
        """Test error handling when test_mode is not a boolean."""
        data = {
            "package_name": "serde",
            "repo_url": "https://crates.io",
            "test_mode": "not_a_bool",
            "package_version": "1.0.0",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("test_mode", str(ctx.exception))

    def test_invalid_package_version(self):
        """Test error handling when package_version is empty."""
        data = {
            "package_name": "serde",
            "repo_url": "https://crates.io",
            "test_mode": False,
            "package_version": "",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("package_version", str(ctx.exception))

    def test_negative_max_depth(self):
        """Test error handling when max_depth is negative."""
        data = {
            "package_name": "serde",
            "repo_url": "https://crates.io",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": -1,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("max_depth", str(ctx.exception))

    def test_invalid_max_depth_type(self):
        """Test error handling when max_depth is not an integer."""
        data = {
            "package_name": "serde",
            "repo_url": "https://crates.io",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": "deep",
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("max_depth", str(ctx.exception))

    def _run_cli(self, config_text, args):
        """Run CLI with temporary config, return exit code and stdout."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.toml")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(config_text)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["--config", path] + args)
        return code, out.getvalue() + err.getvalue()

    def test_cli_stage_one_success(self):
        """Stage 1 prints parameters without touching the network."""
        code, output = self._run_cli(
            'package_name = "test_pkg"\n'
            'repo_url = "https://index.crates.io"\n'
            "test_mode = false\n"
            'package_version = "0.1.0"\n'
            "max_depth = 1\n",
            ["--stage", "1"],
        )
        self.assertEqual(code, 0)
        self.assertIn("package_name: test_pkg", output)

    def test_cli_test_mode_stage_four(self):
        """Stage 4 prints loading order for test repository."""
        code, output = self._run_cli(
            'package_name = "A"\n'
            'repo_url = "test_data/branching.txt"\n'
            "test_mode = true\n"
            'package_version = "1.0.0"\n'
            "max_depth = 5\n",
            ["--stage", "4"],
        )
        self.assertEqual(code, 0)
        self.assertIn("1. E", output)

    def test_cli_unknown_root_in_test_repo(self):
        """Unknown root package in test repository is an error."""
        code, output = self._run_cli(
            'package_name = "Z"\n'
            'repo_url = "test_data/branching.txt"\n'
            "test_mode = true\n"
            'package_version = "1.0.0"\n'
            "max_depth = 5\n",
            ["--stage", "3"],
        )
        self.assertEqual(code, 1)
        self.assertIn("not found", output)

    def _run_stage_five(self, extra_args):
        """Run stage 5 on cyclic test graph, return opener mock."""
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.join(tmp, "graph")
            with patch("src.main.open_in_viewer", return_value=True) as opener:
                code, _ = self._run_cli(
                    'package_name = "A"\n'
                    'repo_url = "test_data/cyclic.txt"\n'
                    "test_mode = true\n"
                    'package_version = "1.0.0"\n'
                    "max_depth = 5\n",
                    ["--stage", "5", "--output", base] + extra_args,
                )
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(base + ".svg"))
            self.assertTrue(os.path.exists(base + ".d2"))
        return opener

    def test_cli_stage_five_opens_image(self):
        """Stage 5 saves files and opens the SVG image."""
        opener = self._run_stage_five([])
        opener.assert_called_once()
        self.assertTrue(opener.call_args[0][0].endswith("graph.svg"))

    def test_cli_stage_five_no_open(self):
        """Option --no-open keeps the image closed."""
        opener = self._run_stage_five(["--no-open"])
        opener.assert_not_called()

    def test_invalid_version_format(self):
        """Version must look like X.Y.Z."""
        data = {
            "package_name": "serde",
            "repo_url": "https://index.crates.io",
            "test_mode": False,
            "package_version": "latest",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("package_version", str(ctx.exception))

    def test_repo_url_must_be_http_in_real_mode(self):
        """Non-test mode requires http(s) repository URL."""
        data = {
            "package_name": "serde",
            "repo_url": "index.crates.io",
            "test_mode": False,
            "package_version": "1.0.0",
            "max_depth": 2,
        }
        with self.assertRaises(ConfigError) as ctx:
            validate_config(data)
        self.assertIn("repo_url", str(ctx.exception))

    def test_cli_execution_error(self):
        """Test CLI error return code when config is invalid."""
        with io.StringIO() as captured_err:
            with redirect_stderr(captured_err):
                exit_code = main(["--config", "non_existent.toml"])
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
