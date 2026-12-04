"""Gateway entitlement check: classification and role are both checked before retrieval.

The policy fails closed: an asset without a classification or without a named
owner is never served, because it has not been through the classification gate.
"""
from __future__ import annotations

from dataclasses import dataclass

LEVELS = {"public": 0, "internal": 1, "confidential": 2, "personal": 3, "restricted": 4}


@dataclass(frozen=True)
class Asset:
    name: str
    classification: str | None
    owner: str | None
    allowed_roles: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


def check(asset: Asset, role: str, role_clearance: str) -> Decision:
    if asset.classification is None:
        return Decision(False, "unclassified asset: not indexed, not served")
    if asset.owner is None:
        return Decision(False, "no named owner: classification incomplete")
    if asset.classification not in LEVELS or role_clearance not in LEVELS:
        return Decision(False, "unknown classification level")
    if LEVELS[asset.classification] > LEVELS[role_clearance]:
        return Decision(False, f"clearance {role_clearance} below {asset.classification}")
    if asset.classification in {"personal", "restricted"} and role not in asset.allowed_roles:
        return Decision(False, f"role {role} not in allowed roles for {asset.classification} asset")
    return Decision(True, "entitled")
