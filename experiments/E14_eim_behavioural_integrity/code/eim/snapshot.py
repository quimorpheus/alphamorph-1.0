"""Package stub: the private snapshot is not included; package mode uses EIM_CF2_DIR and EXPECTED-SOURCES.json (K6)."""
import os
from .common import EIM_DIR

SNAPSHOT_JSON = os.path.join(EIM_DIR, "SNAPSHOT.json")
CF2_REF = "fb11d44"


def verify(quiet=False):
    raise SystemExit("private snapshot not available in the package; set EIM_CF2_DIR and EIM_EXPECTED_SOURCES")


def cf2_root():
    return os.path.join(EIM_DIR, "snap", "cf2-%s" % CF2_REF)
