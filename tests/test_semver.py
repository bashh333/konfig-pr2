"""Unit tests for Cargo version requirement matching."""

import unittest

from src.semver import SemverError, parse_version, select_best

VERSIONS = [
    "0.1.0",
    "0.2.3",
    "0.2.9",
    "0.3.0",
    "1.0.0",
    "1.0.63",
    "1.2.0",
    "1.9.9",
    "2.0.0",
    "2.1.0-beta.1",
]


class TestSemver(unittest.TestCase):
    """Test suite for semver parsing and requirement selection."""

    def test_parse_release_and_prerelease(self):
        """Release versions parse to tuples, pre-releases to None."""
        self.assertEqual(parse_version("1.2.3+build.5"), (1, 2, 3))
        self.assertIsNone(parse_version("2.0.0-rc.1"))
        with self.assertRaises(SemverError):
            parse_version("1.2")

    def test_caret_requirements(self):
        """Caret allows changes that keep the left-most non-zero part."""
        self.assertEqual(select_best(VERSIONS, "^1.0.63"), "1.9.9")
        self.assertEqual(select_best(VERSIONS, "1.0"), "1.9.9")
        self.assertEqual(select_best(VERSIONS, "^0.2.3"), "0.2.9")
        self.assertEqual(select_best(VERSIONS, "^0"), "0.3.0")

    def test_tilde_and_exact(self):
        """Tilde allows patch updates, '=' pins the version."""
        self.assertEqual(select_best(VERSIONS, "~1.0.0"), "1.0.63")
        self.assertEqual(select_best(VERSIONS, "=1.2.0"), "1.2.0")
        self.assertIsNone(select_best(VERSIONS, "=1.2.1"))

    def test_ranges_and_wildcards(self):
        """Comparators combine with commas; wildcards match any part."""
        self.assertEqual(select_best(VERSIONS, ">=1, <2"), "1.9.9")
        self.assertEqual(select_best(VERSIONS, ">1.2"), "2.0.0")
        self.assertEqual(select_best(VERSIONS, "<=0.2"), "0.2.9")
        self.assertEqual(select_best(VERSIONS, "1.*"), "1.9.9")
        self.assertEqual(select_best(VERSIONS, "*"), "2.0.0")

    def test_invalid_requirement(self):
        """Malformed requirement raises SemverError."""
        with self.assertRaises(SemverError):
            select_best(VERSIONS, "^abc")


if __name__ == "__main__":
    unittest.main()
