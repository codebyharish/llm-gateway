"""How good is "Hide private details"? Tests it on labelled lines and prints every mistake.

    .venv\\Scripts\\python -m tools.check_privacy
"""

import re
import sys
from pathlib import Path

from app.privacy.find import find
from tools.score import precision_recall

LINES = Path(__file__).parent.parent / "tests" / "data" / "private_lines.txt"
MARK = re.compile(r"<<(email|phone|key)\|(.+?)>>")


def read(line: str) -> tuple[str, set]:
    """Take the marks out of a line. Returns the plain text and where the private parts are."""
    text, truth, last = "", set(), 0
    for m in MARK.finditer(line):
        text += line[last : m.start()]
        truth.add((m[1], len(text), len(text) + len(m[2])))
        text += m[2]
        last = m.end()
    return text + line[last:], truth


def main() -> int:
    lines = [x for x in LINES.read_text("utf-8").splitlines() if x and not x.startswith("#")]
    all_found, all_truth, missed, mistakes = set(), set(), [], []
    for number, line in enumerate(lines):
        text, truth = read(line)
        found = {(f.kind, f.start, f.end) for f in find(text)}
        all_found |= {(number, *f) for f in found}
        all_truth |= {(number, *t) for t in truth}
        missed += [f"{k}: {text[a:b]!r} in {text!r}" for k, a, b in sorted(truth - found)]
        mistakes += [f"{k}: {text[a:b]!r} in {text!r}" for k, a, b in sorted(found - truth)]
    print(f"{len(lines)} lines with {len(all_truth)} private details\n")
    for kind in ("email", "phone", "key", None):
        pick = lambda s, kind=kind: {x for x in s if kind is None or x[1] == kind}  # noqa: E731
        precision, recall = precision_recall(pick(all_found), pick(all_truth))
        print(f"{kind or 'all':<6} precision {precision:.1%}   recall {recall:.1%}   ({len(pick(all_truth))} details)")
    print("\nMissed:", *(missed or ["nothing"]), sep="\n   ")
    print("\nHidden by mistake:", *(mistakes or ["nothing"]), sep="\n   ")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
