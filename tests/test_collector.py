"""Unit tests for Cargo dependency collection from sparse index."""

import unittest
from unittest.mock import patch
import urllib.error

from src.collector import (
    CollectorError,
    CratesIoProvider,
    build_package_url,
    extract_dependencies,
    fetch_package_lines,
    get_crates_io_prefix,
    get_direct_dependencies,
    parse_index_entries,
    parse_version_deps,
    resolve_version,
)

INDEX = {
    "root": [
        '{"vers": "1.0.0", "deps": ['
        '{"name": "alias", "package": "leaf", "req": "^0.2",'
        ' "kind": "normal", "optional": false},'
        '{"name": "mid", "req": "~1.1", "kind": "normal"}]}'
    ],
    "mid": [
        '{"vers": "1.1.0", "deps": []}',
        '{"vers": "1.1.5", "deps": ['
        '{"name": "leaf", "req": "=0.2.1", "kind": "normal"}]}',
        '{"vers": "1.2.0", "deps": []}',
    ],
    "leaf": [
        '{"vers": "0.2.1", "deps": []}',
        '{"vers": "0.2.7", "deps": []}',
        '{"vers": "0.2.9", "yanked": true, "deps": []}',
        '{"vers": "0.3.0", "deps": []}',
    ],
}


def fake_fetch(url):
    """Return fake sparse index lines for the crate in URL."""
    return INDEX[url.rsplit("/", 1)[-1]]


class TestCollector(unittest.TestCase):
    """Test suite for sparse index URL building and dependency extraction."""

    def test_prefix_single_letter(self):
        """Test prefix computation for single-letter package name."""
        prefix = get_crates_io_prefix("a")
        self.assertEqual(prefix, "1/a")

    def test_prefix_two_letters(self):
        """Test prefix computation for two-letter package name."""
        prefix = get_crates_io_prefix("cc")
        self.assertEqual(prefix, "2/cc")

    def test_prefix_three_letters(self):
        """Test prefix computation for three-letter package name."""
        prefix = get_crates_io_prefix("foo")
        self.assertEqual(prefix, "3/f/foo")

    def test_prefix_four_or_more_letters(self):
        """Test prefix computation for longer package names."""
        prefix = get_crates_io_prefix("serde")
        self.assertEqual(prefix, "se/rd/serde")

    def test_build_package_url(self):
        """Test assembling package URL with trailing slash handling."""
        url = build_package_url("https://index.crates.io/", "serde")
        self.assertEqual(url, "https://index.crates.io/se/rd/serde")

    def test_parse_version_deps_filters_correctly(self):
        """Test dependency parsing filters non-normal and optional deps."""
        sample_lines = [
            (
                '{"vers": "0.1.0", "deps": ['
                '{"name": "dep_old", "kind": "normal"}'
                "]}"
            ),
            (
                '{"vers": "0.2.0", "deps": ['
                '{"name": "normal_dep", "kind": "normal", "optional": false},'
                '{"name": "dev_dep", "kind": "dev", "optional": false},'
                '{"name": "opt_dep", "kind": "normal", "optional": true},'
                '{"name": "normal_dep", "kind": "normal", "optional": false}'
                "]}"
            ),
        ]
        deps = parse_version_deps(sample_lines, "0.2.0")
        self.assertEqual(deps, ["normal_dep"])

    def test_parse_version_not_found(self):
        """Test error when requested version is not in metadata."""
        sample_lines = ['{"vers": "1.0.0", "deps": []}']
        with self.assertRaises(CollectorError) as ctx:
            parse_version_deps(sample_lines, "2.0.0")
        self.assertIn("not found", str(ctx.exception))

    @patch("src.collector.fetch_package_lines")
    def test_get_direct_dependencies(self, mock_fetch):
        """Test get_direct_dependencies with mocked fetch response."""
        mock_fetch.return_value = [
            (
                '{"vers": "1.0.195", "deps": ['
                '{"name": "serde_derive", "kind": "normal", "optional": false}'
                "]}"
            )
        ]
        deps = get_direct_dependencies(
            "https://index.crates.io", "serde", "1.0.195"
        )
        self.assertEqual(deps, ["serde_derive"])


    def test_renamed_dependency_uses_real_crate(self):
        """Renamed dependency is reported by its real crate name."""
        entry = parse_index_entries(INDEX["root"])[0]
        self.assertEqual(
            extract_dependencies(entry),
            [("leaf", "^0.2"), ("mid", "~1.1")],
        )

    def test_resolve_version_skips_yanked(self):
        """Highest matching non-yanked version is selected."""
        entries = parse_index_entries(INDEX["leaf"])
        self.assertEqual(resolve_version(entries, "^0.2", "leaf"), "0.2.7")
        with self.assertRaises(CollectorError):
            resolve_version(entries, "^5", "leaf")

    @patch("src.collector.fetch_package_lines", side_effect=fake_fetch)
    def test_provider_resolves_transitive_versions(self, _mock):
        """Transitive crates use versions matching their requirements."""
        provider = CratesIoProvider("https://index.test", "root", "1.0.0")
        self.assertEqual(provider("root"), ["leaf", "mid"])
        self.assertEqual(provider("mid"), ["leaf"])
        self.assertEqual(provider.resolve("mid"), "1.1.5")
        self.assertEqual(provider.resolve("leaf"), "0.2.7")
        self.assertEqual(provider.label("mid"), "v1.1.5")

    @patch("src.collector.fetch_package_lines", side_effect=fake_fetch)
    def test_provider_missing_root_version(self, _mock):
        """Unknown root version raises CollectorError."""
        provider = CratesIoProvider("https://index.test", "root", "9.9.9")
        with self.assertRaises(CollectorError) as ctx:
            provider("root")
        self.assertIn("9.9.9", str(ctx.exception))

    @patch("src.collector.time.sleep")
    @patch("src.collector._download")
    def test_fetch_retries_network_errors(self, mock_download, _sleep):
        """Network failures are retried before giving up."""
        mock_download.side_effect = [
            urllib.error.URLError("timeout"),
            '{"vers": "1.0.0"}\n',
        ]
        self.assertEqual(
            fetch_package_lines("https://x/y"), ['{"vers": "1.0.0"}']
        )

    @patch("src.collector._download")
    def test_fetch_not_found_is_not_retried(self, mock_download):
        """HTTP 404 means unknown package and fails immediately."""
        mock_download.side_effect = urllib.error.HTTPError(
            "https://x/y", 404, "Not Found", None, None
        )
        with self.assertRaises(CollectorError) as ctx:
            fetch_package_lines("https://x/y")
        self.assertIn("not found", str(ctx.exception))
        self.assertEqual(mock_download.call_count, 1)


if __name__ == "__main__":
    unittest.main()
