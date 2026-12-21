"""Persistent, deduplicated energy totals for Clever charging sessions."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from typing import Any

@dataclass
class EnergyTotal:
    """Monotonic total and high-water marks keyed by stable session ID."""
    total_kwh: float = 0.0
    session: str | None = None
    session_kwh: float = 0.0
    sessions: dict[str, float] = field(default_factory=dict)

    def update(self, session: str | None, session_kwh: float | None) -> bool:
        """Add only the energy not previously observed for this session."""
        if session is None or session_kwh is None or session_kwh < 0:
            return False
        previous = self.sessions.get(session)
        if previous is None:
            self.sessions[session] = float(session_kwh)
            self.total_kwh += float(session_kwh)
            changed = session_kwh > 0
        elif session_kwh > previous:
            self.sessions[session] = float(session_kwh)
            self.total_kwh += float(session_kwh - previous)
            changed = True
        else:
            changed = False
        self.session = session
        self.session_kwh = max(float(session_kwh), previous or 0.0)
        return changed

    def start_from(self, session: str | None, session_kwh: float | None) -> None:
        """Record a pre-existing session as a baseline without counting it."""
        if session is None or session_kwh is None or session_kwh < 0:
            return
        self.sessions[session] = max(self.sessions.get(session, 0.0), float(session_kwh))
        self.session = session
        self.session_kwh = float(session_kwh)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnergyTotal:
        sessions = data.get("sessions") or {}
        result = cls(total_kwh=float(data.get("total_kwh") or 0.0),
                     session=data.get("session"),
                     session_kwh=float(data.get("session_kwh") or 0.0),
                     sessions={str(key): float(value) for key, value in sessions.items()})
        if "sessions" not in data and result.session is not None:
            result.sessions[result.session] = result.session_kwh
        # Older releases stored pre-existing session high-water marks without
        # adding them to total_kwh. On restore, their sum reveals the uncounted
        # baseline. For ledgers created by current releases, the values already
        # equal the total, so this is a no-op.
        result.total_kwh = max(result.total_kwh, sum(result.sessions.values()))
        return result
