"""Give each passage a stable ID based on the source and character offsets."""

from hashlib import sha256


def sentences(source):
    import re

    digest = sha256(source.encode()).hexdigest()
    return {
        f"P{i:02}": {"id": f"passage:{digest}:{m.start()}:{m.end()}", "text": m.group().strip()}
        for i, m in enumerate(re.finditer(r"[^.!?]+[.!?]*|[.!?]+", source), 1)
        if m.group().strip()
    }
