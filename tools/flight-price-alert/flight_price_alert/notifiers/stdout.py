from __future__ import annotations


class StdoutNotifier:
    def send(self, text: str) -> None:
        print(text)
        print()
