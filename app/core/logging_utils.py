from __future__ import annotations

import json
import logging
from collections.abc import Mapping


def log_json(logger: logging.Logger, level: int, event: str, **fields: object) -> None:
    payload: dict[str, object] = {"event": event}
    for key, value in fields.items():
        if isinstance(value, Mapping):
            payload[key] = dict(value)
        else:
            payload[key] = value
    logger.log(level, json.dumps(payload, ensure_ascii=False, default=str))
