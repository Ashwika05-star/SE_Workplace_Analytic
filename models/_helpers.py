from datetime import datetime


def now() -> datetime:
    """Local time for timestamps. Single helper so every model stamps times the same way."""
    return datetime.now()
