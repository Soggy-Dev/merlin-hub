"""How many requests each model got per Google day, kept in the database so a restart forgets nothing."""
from typing import Dict, Optional, Tuple

from sqlalchemy import text

import db

_TAKE = text(
    "INSERT INTO model_calls (day, model, calls, failed) VALUES (:day, :model, 1, 0) "
    "ON CONFLICT (day, model) DO UPDATE SET calls = model_calls.calls + 1 WHERE model_calls.calls < :cap RETURNING calls"
)


class Counts:
    def __init__(self, engine=None):
        self._engine = engine or db.engine

    def take(self, day: str, model: str, cap: Optional[int]) -> bool:
        """Counts one request before it is sent. False, and nothing counted, once the cap is reached: one statement, so two audits cannot share the last one."""
        if cap is not None and cap <= 0:
            return False
        with self._engine.begin() as conn:
            return conn.execute(_TAKE, {"day": day, "model": model, "cap": 2**31 - 1 if cap is None else cap}).first() is not None

    def failed(self, day: str, model: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(text("UPDATE model_calls SET failed = failed + 1 WHERE day = :day AND model = :model"), {"day": day, "model": model})

    def on(self, day: str) -> Dict[str, Tuple[int, int]]:
        """{model: (requests, how many of them failed)}"""
        with self._engine.connect() as conn:
            return {m: (c, f) for m, c, f in conn.execute(text("SELECT model, calls, failed FROM model_calls WHERE day = :day"), {"day": day})}
