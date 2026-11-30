from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from storage_inspector.__main__ import main
from storage_inspector.app_scan import inspect_app
from storage_inspector.domain import InstalledApp
from storage_inspector.scanner import directory_stats
from storage_inspector.windows_inventory import InventoryResult


class TrackedEntries:
    def __init__(self, paths):
        self.paths = iter(paths)
        self.yielded = 0
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        value = next(self.paths)
        self.yielded += 1
        return value

    def close(self):
        self.closed = True


class MaxEntriesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.a = self.root / "a.txt"
        self.b = self.root / "b.bin"
        self.nested = self.root / "nested"
        self.nested.mkdir()
        self.a.write_bytes(b"abc")
        self.b.write_bytes(b"de")
        (self.nested / "c.txt").write_bytes(b"f")

    def cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_default_counts_root_directories_and_files_without_a_limit(self):
        result = directory_stats(self.root)
        self.assertEqual((result.entries_visited, result.file_count, result.logical_bytes), (5, 3, 6))
        self.assertIsNone(result.max_entries)
        self.assertFalse(result.partial)

    def test_root_boundary_never_opens_directory_or_reads_contents(self):
        with patch("storage_inspector.scanner.os.scandir") as scan, \
                patch.object(Path, "open", side_effect=AssertionError("no content reads")):
            result = directory_stats(self.root, max_entries=1)
        scan.assert_not_called()
        self.assertEqual((result.entries_visited, result.file_count), (1, 0))
        self.assertEqual(result.stop_reason, "max_entries")
        self.assertTrue(result.partial)

    def test_file_at_exact_boundary_is_conservatively_partial(self):
        result = directory_stats(self.a, max_entries=1)
        self.assertEqual((result.entries_visited, result.file_count, result.logical_bytes), (1, 1, 3))
        self.assertEqual(result.stop_reason, "max_entries")
        self.assertTrue(result.partial)
        self.assertFalse(directory_stats(self.a, max_entries=2).partial)

    def test_stops_without_fetching_or_stating_an_extra_entry(self):
        entries = TrackedEntries([self.a, self.b, self.nested])
        original = Path.lstat
        visited = []
        def lstat(path, *args, **kwargs):
            visited.append(path)
            return original(path, *args, **kwargs)
        with patch("storage_inspector.scanner.os.scandir", return_value=entries), \
                patch.object(Path, "lstat", lstat):
            result = directory_stats(self.root, max_entries=3)
        self.assertEqual(visited, [self.root, self.a, self.b])
        self.assertEqual((result.entries_visited, result.file_count, entries.yielded), (3, 2, 2))
        self.assertTrue(entries.closed)

    def test_nested_iterators_close_when_limit_is_reached(self):
        outer = TrackedEntries([self.nested])
        inner = TrackedEntries([self.nested / "c.txt"])
        with patch("storage_inspector.scanner.os.scandir", side_effect=[outer, inner]):
            result = directory_stats(self.root, max_entries=3)
        self.assertEqual((result.entries_visited, result.file_count), (3, 1))
        self.assertTrue(outer.closed and inner.closed)
        self.assertEqual(result.stop_reason, "max_entries")

    def test_size_extension_and_pattern_filters_still_consume_entries(self):
        for options, count in [({"min_size": 100}, "size_filtered_files"),
                               ({"include_ext": ["png"]}, "extension_filtered_files"),
                               ({"exclude_patterns": ["*.txt", "*.bin"]}, "pattern_excluded_files")]:
            with self.subTest(options=options), patch("storage_inspector.scanner.os.scandir",
                                                      return_value=TrackedEntries([self.a, self.b])):
                result = directory_stats(self.root, max_entries=3, **options)
            self.assertEqual((result.entries_visited, result.file_count), (3, 0))
            self.assertEqual(getattr(result, count), 2)
            self.assertEqual(result.stop_reason, "max_entries")

    def test_excluded_directory_consumes_one_entry_without_visiting_descendants(self):
        with patch("storage_inspector.scanner.os.scandir",
                   return_value=TrackedEntries([self.nested, self.a])) as scan:
            result = directory_stats(self.root, max_entries=2, exclude_dirs=["nested"])
        self.assertEqual((result.entries_visited, result.excluded_directories), (2, 1))
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(result.stop_reason, "max_entries")

    def test_depth_boundary_counts_root_only(self):
        result = directory_stats(self.root, max_entries=5, max_depth=0)
        self.assertEqual((result.entries_visited, result.depth_limited_directories), (1, 1))
        self.assertIsNone(result.stop_reason)
        self.assertTrue(result.partial)

    def test_failed_metadata_and_skipped_links_consume_entries(self):
        original = Path.lstat
        def lstat(path, *args, **kwargs):
            if path == self.a:
                raise PermissionError("fixture denied")
            if path == self.b:
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            return original(path, *args, **kwargs)
        with patch("storage_inspector.scanner.os.scandir", return_value=TrackedEntries([self.a, self.b])), \
                patch.object(Path, "lstat", lstat):
            result = directory_stats(self.root, max_entries=3)
        self.assertEqual((result.entries_visited, result.error_count, result.skipped), (3, 1, 1))
        self.assertEqual(result.stop_reason, "max_entries")

    def test_hard_link_aliases_consume_entries_before_deduplication(self):
        alias = self.root / "alias.txt"
        os.link(self.a, alias)
        with patch("storage_inspector.scanner.os.scandir", return_value=TrackedEntries([self.a, alias])):
            result = directory_stats(self.root, max_entries=3)
        self.assertEqual((result.entries_visited, result.file_count, result.duplicates), (3, 1, 1))
        self.assertEqual(result.logical_bytes, 3)

    def test_empty_missing_and_fully_enumerated_roots(self):
        empty = self.root / "empty"
        empty.mkdir()
        result = directory_stats(empty, max_entries=2)
        self.assertEqual(result.entries_visited, 1)
        self.assertFalse(result.partial)
        missing = directory_stats(self.root / "missing", max_entries=2)
        self.assertEqual((missing.entries_visited, missing.error_count), (1, 1))
        self.assertIsNone(missing.stop_reason)

    def test_existing_time_and_file_limits_keep_priority(self):
        with patch("storage_inspector.scanner.os.scandir", return_value=TrackedEntries([self.a])):
            result = directory_stats(self.root, max_entries=2, max_files=1)
        self.assertEqual(result.stop_reason, "max_files")
        with patch("storage_inspector.scanner.time.monotonic", side_effect=[0, 2]):
            result = directory_stats(self.root, max_entries=1, max_seconds=1)
        self.assertEqual((result.stop_reason, result.entries_visited), ("max_seconds", 0))

    def test_invalid_limits_are_rejected_before_filesystem_or_inventory_io(self):
        for value in (0, -1, 1.5, True, "2"):
            with self.subTest(value=value), patch.object(Path, "lstat") as probe:
                with self.assertRaises(ValueError):
                    directory_stats(self.root, max_entries=value)
                with self.assertRaises(ValueError):
                    inspect_app(InventoryResult(), "missing", max_entries=value)
                probe.assert_not_called()
        for args in [("--path", str(self.root), "--max-entries", "0"),
                     ("--app", "missing", "--max-entries", "-1"),
                     ("--list-apps", "--max-entries", "2")]:
            with self.subTest(args=args), patch("storage_inspector.__main__.discover_inventory") as discover:
                with self.assertRaises(SystemExit) as error:
                    self.cli(*args)
                self.assertEqual(error.exception.code, 2)
                discover.assert_not_called()

    def test_json_csv_ndjson_and_progress_report_partial_consistently(self):
        for fmt in ("json", "csv", "ndjson"):
            with self.subTest(fmt=fmt), patch("storage_inspector.scanner.os.scandir",
                                              return_value=TrackedEntries([self.a, self.b])):
                code, out, err = self.cli("--path", str(self.root), "--max-entries", "2",
                                          "--format", fmt, "--progress")
            self.assertEqual(code, 2)
            if fmt == "json":
                report = json.loads(out)
            elif fmt == "csv":
                report = json.loads(err.splitlines()[-1])
                self.assertEqual(len(out.splitlines()), 2)
            else:
                rows = [json.loads(line) for line in out.splitlines()]
                self.assertEqual([row["event"] for row in rows], ["file", "summary"])
                self.assertEqual(rows[-1]["exit_code"], 2)
                report = rows[-1]["report"]
            self.assertEqual((report["entries_visited"], report["max_entries"], report["file_count"]), (2, 2, 1))
            self.assertEqual(report["stop_reason"], "max_entries")
            self.assertTrue(report["partial"])
            updates = [json.loads(line[len("progress "):]) for line in err.splitlines()
                       if line.startswith("progress ")]
            self.assertEqual(updates[-1]["stop_reason"], "max_entries")

    def test_application_scan_keeps_limit_inside_selected_install_location(self):
        inv = InventoryResult([InstalledApp("fixture", "Fixture", install_location=str(self.root))])
        with patch("storage_inspector.__main__.os", SimpleNamespace(name="nt")), \
                patch("storage_inspector.__main__.discover_inventory", return_value=inv), \
                patch("storage_inspector.scanner.os.scandir", return_value=TrackedEntries([self.a, self.b])):
            code, out, _ = self.cli("--app", "fixture", "--max-entries", "2")
        report = json.loads(out)
        self.assertEqual(code, 2)
        self.assertEqual((report["scan"]["max_entries"], report["scan"]["entries_visited"]), (2, 2))
        self.assertEqual(report["scan"]["path"], str(self.root))
        self.assertTrue(report["partial"])

    def test_interrupt_retains_visited_entries_and_closes_iterator(self):
        entries = TrackedEntries([self.a, self.b])
        def interrupt(*args):
            raise KeyboardInterrupt
        with patch("storage_inspector.scanner.os.scandir", return_value=entries):
            result = directory_stats(self.root, max_entries=10, on_file=interrupt)
        self.assertEqual((result.entries_visited, result.file_count, result.stop_reason), (2, 1, "interrupted"))
        self.assertTrue(entries.closed)


if __name__ == "__main__":
    unittest.main()
