"""mlip-fuzz: Deterministic metamorphic & differential fuzzer for uMLIPs."""

from mlip_fuzz.fuzzer import FuzzHit, run_fuzz_campaign
from mlip_fuzz.runner import assert_physical_invariants, audit_calculator, run_audit
from mlip_fuzz.types import AuditReport, Finding

__version__ = "0.2.0"
__all__ = [
    "__version__",
    "AuditReport",
    "Finding",
    "FuzzHit",
    "audit_calculator",
    "assert_physical_invariants",
    "run_audit",
    "run_fuzz_campaign",
]
