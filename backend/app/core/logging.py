from __future__ import annotations

import logging
import sys

from .config import BACKEND_DIR


def setup_logging(level: str = "INFO") -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")  # console Windows mặc định cp1252
        except (AttributeError, ValueError):
            pass
    log_dir = BACKEND_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    if not any(getattr(h, "_courserec", False) for h in root.handlers):
        for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_dir / "app.log", encoding="utf-8")):
            h.setFormatter(fmt)
            h._courserec = True  # type: ignore[attr-defined]
            root.addHandler(h)
    for noisy in ("sqlalchemy.engine", "urllib3", "httpx", "sentence_transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
