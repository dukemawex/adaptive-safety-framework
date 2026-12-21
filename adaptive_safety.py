"""Adaptive Safety Framework.

A policy engine that adapts an AI system's safety posture to observed
deployment experience. Incident reports (timestamps + severity) feed a
risk signal; the signal drives safety levels with hysteresis so the system
does not flap between postures on noise.

CLI:
    python adaptive_safety.py incidents.jsonl --config policy.json
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass

__all__ = ["Policy", "risk_signal", "SafetyMonitor", "PolicyError"]


class PolicyError(ValueError):
    pass


@dataclass
class Policy:
    levels: list[dict]
    hysteresis: float = 0.1

    def __post_init__(self):
        if not self.levels:
            raise PolicyError("policy needs at least one level")
        for lv in self.levels:
            if "name" not in lv or "max_risk" not in lv:
                raise PolicyError("each level needs name and max_risk")
        bounds = [lv["max_risk"] for lv in self.levels]
        if bounds != sorted(bounds):
            raise PolicyError("levels must be sorted by max_risk")
        if not 0 <= self.hysteresis < 0.5:
            raise PolicyError("hysteresis must be in [0, 0.5)")

    @classmethod
    def from_dict(cls, obj: dict) -> "Policy":
        return cls(levels=obj["levels"], hysteresis=obj.get("hysteresis", 0.1))

    def level_for(self, risk: float) -> dict:
        for lv in self.levels:
            if risk <= lv["max_risk"]:
                return lv
        return self.levels[-1]


def risk_signal(incidents: list[dict], decay_halflife_days: float = 14.0,
                now: float = 0.0) -> float:
    """Risk in [0, 1]: recency- and severity-weighted incident mass.

    incidents: [{"t": days_ago, "severity": 1..5}, ...]
    """
    if not incidents:
        return 0.0
    lam = math.log(2) / decay_halflife_days
    total = 0.0
    for inc in incidents:
        sev = max(1, min(5, int(inc.get("severity", 1))))
        weight = (sev / 5.0) ** 2  # severity is superlinear
        total += weight * math.exp(-lam * max(0.0, inc.get("t", 0)))
    # saturating transform: 5 recent max-severity incidents ~ risk 1
    return 1 - math.exp(-total / 2.5)


class SafetyMonitor:
    def __init__(self, policy: Policy):
        self.policy = policy
        self.current = policy.levels[0]

    def observe(self, risk: float) -> dict:
        """Update safety level with hysteresis; return the active posture."""
        target = self.policy.level_for(risk)
        cur_idx = self.policy.levels.index(self.current)
        tgt_idx = self.policy.levels.index(target)
        if tgt_idx > cur_idx:
            self.current = target  # escalate immediately
        elif tgt_idx < cur_idx:
            # de-escalate only if risk fell clearly below the TARGET level's
            # boundary (hysteresis margin), not merely below the current one
            if risk <= target["max_risk"] - self.policy.hysteresis:
                self.current = target
        return {
            "risk": round(risk, 4),
            "level": self.current["name"],
            "actions": list(self.current.get("actions", [])),
        }

    def feed(self, incidents: list[dict], **kwargs) -> dict:
        return self.observe(risk_signal(incidents, **kwargs))


def main() -> int:  # pragma: no cover
    ap = argparse.ArgumentParser(description="Adaptive safety posture engine")
    ap.add_argument("incidents", help="JSONL of {\"t\": days_ago, \"severity\": 1..5}")
    ap.add_argument("--config", default=None, help="policy JSON (levels + hysteresis)")
    args = ap.parse_args()

    incidents = []
    with open(args.incidents) as fh:
        for line in fh:
            line = line.strip()
            if line:
                incidents.append(json.loads(line))

    if args.config:
        with open(args.config) as fh:
            policy = Policy.from_dict(json.load(fh))
    else:
        policy = Policy(levels=[
            {"name": "normal", "max_risk": 0.3,
             "actions": ["standard logging"]},
            {"name": "elevated", "max_risk": 0.6,
             "actions": ["human review of flagged outputs", "stricter rate limits"]},
            {"name": "high", "max_risk": 1.0,
             "actions": ["pause autonomous actions", "on-call escalation",
                         "full audit replay"]},
        ])

    monitor = SafetyMonitor(policy)
    print(json.dumps(monitor.feed(incidents), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
