# infrastructure/excel/normalization.py
from __future__ import annotations

import re
from typing import Any


def normalize_dni(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip().upper()
    s = re.sub(r"[^0-9A-Z]", "", s)
    return s or None


def normalize_concept(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    # Homogeneizamos '2.1.3' -> '2.1.3.'
    if s and s[-1] != ".":
        s = f"{s}."
    return s
