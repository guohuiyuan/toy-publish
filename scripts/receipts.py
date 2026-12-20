"""Finish local receipts even if a Windows indexer briefly holds the file."""
import json
import time


def finish(record, stamp):
    tmp = record.with_suffix(".tmp")
    tmp.write_text(json.dumps(stamp, ensure_ascii=False, indent=2), encoding="utf8")
    # Only retry the filesystem operation, never the external submission.
    for delay in (0.05, 0.15, 0.4, None):
        try:
            tmp.replace(record)
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)
