from __future__ import annotations

import ctypes
import sys


def set_process_title(title: str) -> None:
    try:
        import setproctitle  # type: ignore
    except ImportError:
        pass
    else:
        setproctitle.setproctitle(title)
        return

    try:
        libc = ctypes.CDLL(None)
        prctl = getattr(libc, "prctl", None)
        if prctl is not None:
            prctl(15, ctypes.c_char_p(title.encode("utf-8")[:15]), 0, 0, 0)
    except Exception:
        pass

    try:
        sys.argv[0] = title
    except Exception:
        pass
