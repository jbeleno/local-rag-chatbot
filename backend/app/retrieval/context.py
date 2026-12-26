"""What the search reads of each chunk: its text plus where it comes from."""

import re
from pathlib import PurePath


def in_context(filename: str, section: str, text: str) -> str:
    """``manual router › Garantía`` before the text: a section rarely repeats its own subject."""
    title = re.sub(r"[-_\s]+", " ", PurePath(filename).stem)
    return f"{title} › {section}\n{text}" if section else f"{title}\n{text}"
