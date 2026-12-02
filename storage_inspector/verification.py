"""Bounded second-pass file counts; equal counts do not imply equal contents."""
from pathlib import Path
import time

from .scanner import directory_stats


VERIFY_MAX_ENTRIES = 10_000
VERIFY_MAX_SECONDS = 10.0


def _incomplete(stats):
    return bool(stats.stop_reason or stats.error_count or stats.skipped or stats.depth_limited_directories)


def verified_stats(path, **options):
    entries = min(options.get("max_entries") or VERIFY_MAX_ENTRIES, VERIFY_MAX_ENTRIES)
    seconds = min(options.get("max_seconds") or VERIFY_MAX_SECONDS, VERIFY_MAX_SECONDS)
    deadline = time.monotonic() + seconds
    progress = options.pop("on_progress", None)

    def first_progress(stats, *, finished=False):
        if not finished:
            progress(stats)

    first = directory_stats(
        path, **{**options, "max_entries": entries, "max_seconds": seconds,
                 "on_progress": first_progress if progress is not None else None},
    )
    verification = {
        "status": "incomplete", "reason": "first_pass_incomplete",
        "first_count": first.file_count, "second_count": None, "difference": None,
        "second_entries_visited": 0, "second_error_count": 0, "second_skipped": 0,
        "second_stop_reason": None, "entry_limit": entries, "time_limit_seconds": seconds,
    }
    first.verification = verification
    if not _incomplete(first):
        remaining_entries = entries - first.entries_visited
        remaining_seconds = deadline - time.monotonic()
        if remaining_entries <= 0 or remaining_seconds <= 0:
            verification["reason"] = "verification_budget_exhausted"
        else:
            selection = {key: options[key] for key in (
                "max_files", "max_depth", "min_size", "include_ext", "exclude_ext",
                "exclude_dirs", "exclude_patterns", "max_error_details",
            ) if key in options}
            try:
                second = directory_stats(
                    Path(first.path), **selection, max_entries=remaining_entries,
                    max_seconds=remaining_seconds, _count_only=True,
                )
                verification["second_count"] = second.file_count
                verification["second_entries_visited"] = second.entries_visited
                verification["second_error_count"] = second.error_count
                verification["second_skipped"] = second.skipped
                verification["second_stop_reason"] = second.stop_reason
                if _incomplete(second):
                    verification["reason"] = "second_pass_incomplete"
                    if second.stop_reason == "interrupted":
                        first.stop_reason = "interrupted"
                else:
                    difference = second.file_count - first.file_count
                    verification.update(
                        status="count_mismatch" if difference else "counts_match",
                        reason="file_count_changed" if difference else None,
                        difference=difference,
                    )
            except KeyboardInterrupt:
                first.stop_reason = "interrupted"
                verification["reason"] = "second_pass_interrupted"
    if progress is not None:
        progress(first, finished=True)
    return first
