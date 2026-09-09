from __future__ import annotations

import json
import sys
from typing import Any


class ConsoleNotifier:
    """Prints the messages that would be sent (dry-run)."""

    name = "console"

    def send(self, messages: list[dict[str, Any]]) -> bool:
        for m in messages:
            if m.get("type") == "text":
                print(m["text"])
            else:
                print(json.dumps(m, ensure_ascii=False, indent=2))
        sys.stdout.flush()
        return True
