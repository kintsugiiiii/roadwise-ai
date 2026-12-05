"""Backward-compatible database imports.

The persistence implementation lives in ``app.models.database`` so the
application can grow without changing existing integration points.
"""

from .models.database import *
