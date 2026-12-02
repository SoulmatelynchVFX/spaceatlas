from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from storage_inspector.__main__ import main
from storage_inspector.app_scan import inspect_app
from storage_inspector.domain import InstalledApp
from storage_inspector.scanner import directory_stats
from storage_inspector.windows_inventory import InventoryResult


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / "a.txt").write_bytes(b"abc")
        (self.root / "nested").mkdir()
        (self.root / "nested/b.txt").write_bytes(b"de")

    def cli(self, *args):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(["--path", str(self.root), "--verify", *args])
        return code, output.getvalue(), errors.getvalue()

    def between_passes(self, mutate):
        calls = []
        def scan(path, **options):
            result = directory_stats(path, **options)
            calls.append(result)
            if len(calls) == 1:
                mutate()
            return result
        return scan, calls

    def test_default_does_not_verify_and_two_complete_counts_match(self):
        self.assertIsNone(directory_stats(self.root).verification)
        with patch.object(Path, "open", side_effect=AssertionError("file contents must not be read")):
            stats = directory_stats(self.root, verify=True)
        self.assertEqual((stats.file_count, stats.logical_bytes), (2, 5))
        self.assertEqual(stats.verification["status"], "counts_match")
        self.assertEqual(stats.verification["difference"], 0)
        self.assertEqual(stats.verification["second_entries_visited"], 4)
        self.assertFalse(stats.partial)

    def test_count_changes_return_nonzero_with_signed_difference(self):
        for change in (1, -1):
            with self.subTest(change=change):
                added = self.root / "added.txt"
                if added.exists():
                    added.unlink()
                target = self.root / "nested/b.txt"
                target.write_bytes(b"de")
                mutate = (lambda: added.write_bytes(b"x")) if change == 1 else target.unlink
                scan, _ = self.between_passes(mutate)
                with patch("storage_inspector.verification.directory_stats", side_effect=scan):
                    code, text, _ = self.cli()
                result = json.loads(text)
                self.assertEqual(code, 2)
                self.assertTrue(result["partial"])
                self.assertEqual(result["verification"]["status"], "count_mismatch")
                self.assertEqual(result["verification"]["difference"], change)

    def test_matching_counts_do_not_recalculate_bytes_or_prove_unchanged_content(self):
        scan, _ = self.between_passes(lambda: (self.root / "a.txt").write_bytes(b"different data"))
        with patch("storage_inspector.verification.directory_stats", side_effect=scan):
            stats = directory_stats(self.root, verify=True)
        self.assertEqual(stats.verification["status"], "counts_match")
        self.assertEqual(stats.logical_bytes, 5)

    def test_filters_and_hard_link_deduplication_have_the_same_scope(self):
        os.link(self.root / "a.txt", self.root / "alias.txt")
        (self.root / "ignore.bin").write_bytes(b"long enough")
        (self.root / "excluded").mkdir()
        (self.root / "excluded/c.txt").write_bytes(b"abcdef")
        stats = directory_stats(self.root, verify=True, include_ext=["txt"], min_size=2,
                                exclude_dirs=["excluded"], exclude_patterns=["ignore.*"])
        self.assertEqual(stats.file_count, 2)
        self.assertEqual(stats.verification["status"], "counts_match")
        self.assertEqual(stats.verification["second_count"], 2)
        self.assertTrue(stats.partial)

    def test_both_passes_share_the_entry_budget(self):
        stats = directory_stats(self.root, verify=True, max_entries=6)
        self.assertLessEqual(stats.entries_visited + stats.verification["second_entries_visited"], 6)
        self.assertEqual(stats.verification["status"], "incomplete")
        self.assertEqual(stats.verification["reason"], "second_pass_incomplete")
        self.assertEqual(stats.verification["second_stop_reason"], "max_entries")
        self.assertIsNone(stats.verification["difference"])
        self.assertTrue(stats.partial)

    def test_first_pass_limit_does_not_start_a_second_pass(self):
        scan, calls = self.between_passes(lambda: None)
        with patch("storage_inspector.verification.directory_stats", side_effect=scan):
            stats = directory_stats(self.root, verify=True, max_files=1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(stats.verification["status"], "incomplete")
        self.assertIsNone(stats.verification["second_count"])

    def test_depth_boundary_and_unreadable_roots_cannot_report_a_match(self):
        for target, options in [(self.root, {"max_depth": 0}), (self.root / "missing", {})]:
            with self.subTest(target=target):
                stats = directory_stats(target, verify=True, **options)
                self.assertEqual(stats.verification["status"], "incomplete")
                self.assertIsNone(stats.verification["second_count"])
                self.assertTrue(stats.partial)

    def test_second_pass_errors_are_exposed_without_a_false_difference(self):
        calls = []
        original = Path.lstat
        def scan(path, **options):
            calls.append(path)
            if len(calls) == 2:
                def lstat(current, *args, **kwargs):
                    if current.name == "a.txt":
                        raise PermissionError("fixture denied")
                    return original(current, *args, **kwargs)
                with patch.object(Path, "lstat", lstat):
                    return directory_stats(path, **options)
            return directory_stats(path, **options)
        with patch("storage_inspector.verification.directory_stats", side_effect=scan):
            stats = directory_stats(self.root, verify=True)
        self.assertEqual(stats.verification["second_error_count"], 1)
        self.assertEqual(stats.verification["status"], "incomplete")
        self.assertIsNone(stats.verification["difference"])
        self.assertTrue(stats.partial)

    def test_shared_time_budget_can_expire_before_verification(self):
        clock = SimpleNamespace(monotonic=iter((0.0, 11.0)).__next__)
        with patch("storage_inspector.verification.time", clock):
            stats = directory_stats(self.root, verify=True)
        self.assertEqual(stats.verification["reason"], "verification_budget_exhausted")
        self.assertIsNone(stats.verification["second_count"])
        self.assertTrue(stats.partial)

    def test_interruption_during_verification_returns_130_with_the_first_result(self):
        first = directory_stats(self.root)
        with patch("storage_inspector.verification.directory_stats", side_effect=[first, KeyboardInterrupt]):
            code, text, _ = self.cli()
        report = json.loads(text)
        self.assertEqual(code, 130)
        self.assertEqual(report["file_count"], 2)
        self.assertEqual(report["stop_reason"], "interrupted")
        self.assertEqual(report["verification"]["status"], "incomplete")

    def test_csv_and_ndjson_emit_first_pass_files_only(self):
        for format in ("csv", "ndjson"):
            with self.subTest(format=format):
                code, text, err = self.cli("--format", format)
                self.assertEqual(code, 0)
                self.assertEqual(len(text.splitlines()), 3)
                report = json.loads(err) if format == "csv" else json.loads(text.splitlines()[-1])["report"]
                self.assertEqual(report["verification"]["status"], "counts_match")

    def test_application_option_preserves_its_explicit_installation_scope(self):
        inventory = InventoryResult(applications=[InstalledApp("sample", "Sample", install_location=str(self.root))])
        with patch("storage_inspector.app_scan.valid_install_location", return_value=True):
            report = inspect_app(inventory, "sample", verify=True)
        self.assertEqual(report["scan"]["verification"]["status"], "counts_match")
        self.assertFalse(report["partial"])

    def test_list_apps_rejects_verification_before_reading_inventory(self):
        with patch("storage_inspector.__main__.discover_inventory") as inventory, \
                redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            main(["--list-apps", "--verify"])
        self.assertEqual(error.exception.code, 2)
        inventory.assert_not_called()


    def test_progress_finishes_once_after_verification(self):
        code, text, err = self.cli("--progress")
        events = [json.loads(line.removeprefix("progress ")) for line in err.splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(sum(event["state"] == "finished" for event in events), 1)
        self.assertEqual(events[-1]["file_count"], 2)
        self.assertEqual(json.loads(text)["verification"]["status"], "counts_match")

    def test_hard_cap_cannot_be_expanded_and_a_single_file_never_opens_a_directory(self):
        with patch("storage_inspector.verification.VERIFY_MAX_ENTRIES", 4):
            stats = directory_stats(self.root, verify=True, max_entries=1000000)
        self.assertEqual(stats.verification["entry_limit"], 4)
        self.assertEqual(stats.verification["status"], "incomplete")
        with patch("storage_inspector.scanner.os.scandir", side_effect=AssertionError("single file")):
            single = directory_stats(self.root / "a.txt", verify=True)
        self.assertEqual(single.verification["status"], "counts_match")
        self.assertEqual(single.file_count, 1)
