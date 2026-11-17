"""Immutable paper risk limits (hash pinned). Reduced from the project's full configuration module: network endpoints, provider and chain settings were removed for this release."""
import hashlib, json, os
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RISK_PATH = os.path.join(ROOT, "risk.json")
RISK_SHA_PATH = os.path.join(ROOT, "risk.sha256")
RISK_SHA256_PINNED = "cd5729ad4aadd3cf9648662297fd2d175dee87a7aa4fe8f17ee94f36ea54eeb5"


class RiskTampered(Exception):
    pass


@dataclass(frozen=True)
class RiskLimits:
    per_token_bps: int
    gross_bps: int
    depth_order_bps: int
    depth_impact_bps: int
    daily_loss_bps: int
    drawdown_bps: int
    leverage: int
    initial_equity_micro: int
    fee_bps: int
    gas_micro: int
    min_order_micro: int
    sha256: str = ""


def load_risk(path=RISK_PATH, sha_path=RISK_SHA_PATH, pinned=None) -> RiskLimits:
    pinned = pinned or RISK_SHA256_PINNED
    with open(path, "rb") as f:
        raw = f.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != pinned:
        raise RiskTampered("risk.json sha256 %s != pinned %s" % (digest, pinned))
    if os.path.exists(sha_path):
        with open(sha_path) as f:
            side = f.read().split()[0]
        if side != digest:
            raise RiskTampered("risk.sha256 file disagrees with risk.json")
    d = json.loads(raw)
    d.pop("_comment", None)
    return RiskLimits(sha256=digest, **d)
