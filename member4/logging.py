"""Append complete, sanitized turn records once, with process-safe deduplication."""
from __future__ import annotations

import dataclasses
import datetime
import json
import math
from pathlib import Path

from filelock import FileLock


def serializable(value):
    if dataclasses.is_dataclass(value):
        return serializable(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(k): serializable(v) for k, v in value.items()
                if str(k).lower() not in {'error_detail', 'password', 'api_key', 'authorization'}}
    if isinstance(value, (list, tuple, set)):
        return [serializable(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if hasattr(value, 'item'):
        return serializable(value.item())
    if hasattr(value, 'iso_format'):
        return value.iso_format()
    raise TypeError(f'Unsupported log value type: {type(value).__name__}')


def append_turn(turn, path='logs/turns.jsonl'):
    """Lock before checking IDs; never overwrite previous conversations.

    Uses a cross-platform file lock. Fail visibly if storage/serialization
    fails; the caller can retry this exact record without repeating service calls.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = serializable(turn)
    record['logging_status'] = 'saved'
    encoded = json.dumps(record, ensure_ascii=False, allow_nan=False)
    with FileLock(str(path) + '.lock', timeout=5), path.open('a+', encoding='utf-8') as stream:
        stream.seek(0)
        for line in stream:
            previous = json.loads(line)  # damaged log is an error, never silently ignored
            if (previous.get('conversation_id'), previous.get('turn_id')) == (turn['conversation_id'], turn['turn_id']):
                return
        stream.seek(0, 2)
        stream.write(encoded + '\n')
        stream.flush()
        import os
        os.fsync(stream.fileno())
