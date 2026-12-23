"""Shared JSON persistence primitives for local workspaces.

The journal filename and atomic replacement contract are kept compatible with
Writing Studio and Quick Capture when an explicit workspace is shared.
"""
import json
import os
import tempfile
from datetime import datetime, timezone

JOURNAL = '.pending-write.json'


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.research-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(text.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
