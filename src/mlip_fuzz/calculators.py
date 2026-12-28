"""Unified calculator registry for reference baselines and pretrained uMLIPs."""

from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from typing import Callable

from ase.calculators.calculator import Calculator

# PyTorch >=2.6 defaults weights_only=True, which breaks e3nn==0.4.4 constants.pt and legacy MLIP checkpoints.
os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")


def _find_cached_path_locally(url: str) -> str | None:
    """Resolve a cached_path URL from local cache metadata without making a network HEAD request."""
    cache_root = Path(
        os.environ.get("CACHED_PATH_CACHE_ROOT", Path.home() / ".cache" / "cached_path")
    )
    if not cache_root.is_dir():
        return None
    for meta_file in cache_root.glob("*.json"):
        try:
            meta = json.loads(meta_file.read_text())
            if meta.get("resource") == url:
                local = Path(meta.get("cached_path", ""))
                if local.is_file():
                    return str(local)
        except Exception:
            continue
    return None


def _load_emt(**kwargs) -> Calculator:
    from ase.calculators.emt import EMT

    return EMT(**kwargs)


def _load_lj(**kwargs) -> Calculator:
    from ase.calculators.lj import LennardJones

    defaults = {"sigma": 2.5, "epsilon": 0.2, "rc": 6.0, "smooth": True}
    defaults.update(kwargs)
    return LennardJones(**defaults)


def _load_mace_mp(model_name: str, device: str = "cpu", default_dtype: str = "float32", **kwargs) -> Calculator:
    try:
        from mace.calculators import mace_mp
    except ImportError as exc:
        raise ImportError(
            "mace-torch is not installed. Run: uv sync --extra mace"
        ) from exc
    return mace_mp(model=model_name, device=device, default_dtype=default_dtype, **kwargs)


def _load_orb(variant: str = "orb_v2", device: str = "cpu", **kwargs) -> Calculator:
    try:
        from orb_models.forcefield import pretrained
    except ImportError as exc:
        raise ImportError(
            "orb-models is not installed. Run: uv sync --extra orb"
        ) from exc

    try:
        from orb_models.forcefield.inference.calculator import ORBCalculator
        is_v07 = True
    except ImportError:
        from orb_models.forcefield.calculator import ORBCalculator
        is_v07 = False

    loader = getattr(pretrained, variant, None)
    if loader is None:
        available = [k for k in dir(pretrained) if k.startswith("orb")]
        raise ValueError(f"Unknown orb variant '{variant}'. Available: {available}")

    if "weights_path" not in kwargs:
        sig = inspect.signature(loader)
        wp_param = sig.parameters.get("weights_path")
        if wp_param is not None and isinstance(wp_param.default, str):
            local = _find_cached_path_locally(wp_param.default)
            if local is not None:
                kwargs["weights_path"] = local

    loaded = loader(device=device, **kwargs)
    if is_v07 and isinstance(loaded, tuple):
        orbff, atoms_adapter = loaded
        return ORBCalculator(orbff, atoms_adapter=atoms_adapter, device=device)
    return ORBCalculator(loaded, device=device)


def _load_sevennet(model_name: str = "7net-0", device: str = "cpu", **kwargs) -> Calculator:
    try:
        from sevenn.calculator import SevenNetCalculator
    except ImportError as exc:
        raise ImportError(
            "sevenn is not installed. Run: uv sync --extra sevennet"
        ) from exc
    return SevenNetCalculator(model=model_name, device=device, **kwargs)


def _load_chgnet(device: str = "cpu", **kwargs) -> Calculator:
    try:
        from chgnet.model.dynamics import CHGNetCalculator
    except ImportError as exc:
        raise ImportError(
            "chgnet is not installed. Run: uv sync --extra chgnet"
        ) from exc
    kwargs.setdefault("on_isolated_atoms", "ignore")
    return CHGNetCalculator(use_device=device, **kwargs)


def _load_mattersim(load_path: str = "MatterSim-v1.0.0-1M.pth", device: str = "cpu", **kwargs) -> Calculator:
    try:
        from mattersim.forcefield import MatterSimCalculator
    except ImportError as exc:
        raise ImportError(
            "mattersim is not installed. Run: uv sync --extra mattersim"
        ) from exc
    cache_home = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    local_ckpt = cache_home / "mattersim" / load_path.lower()
    if local_ckpt.is_file():
        load_path = str(local_ckpt)
    return MatterSimCalculator(load_path=load_path, device=device, **kwargs)


REGISTRY: dict[str, Callable[..., Calculator]] = {
    "emt": _load_emt,
    "lj": _load_lj,
    "mace-mp-small": lambda **kw: _load_mace_mp("small", **kw),
    "mace-mp-medium": lambda **kw: _load_mace_mp("medium", **kw),
    "mace-mpa-0": lambda **kw: _load_mace_mp("medium-mpa-0", **kw),
    "orb-v2": lambda **kw: _load_orb("orb_v2", **kw),
    "orb-v3-conservative": lambda **kw: _load_orb("orb_v3_conservative_inf_omat", **kw),
    "orb-v3-conservative-20": lambda **kw: _load_orb("orb_v3_conservative_20_omat", **kw),
    "orb-v3-direct": lambda **kw: _load_orb("orb_v3_direct_inf_omat", **kw),
    "orb-v3-direct-20": lambda **kw: _load_orb("orb_v3_direct_20_omat", **kw),
    "sevennet-0": lambda **kw: _load_sevennet("7net-0", **kw),
    "sevennet-mf-ompa": lambda **kw: _load_sevennet("7net-mf-ompa", **kw),
    "chgnet": _load_chgnet,
    "mattersim-1m": lambda **kw: _load_mattersim("MatterSim-v1.0.0-1M.pth", **kw),
    "mattersim-5m": lambda **kw: _load_mattersim("MatterSim-v1.0.0-5M.pth", **kw),
}


def load_calculator(name: str, device: str = "cpu", **kwargs) -> Calculator:
    """Instantiate a registered calculator by short name."""
    if name not in REGISTRY:
        raise ValueError(
            f"Unknown model '{name}'. Registered models: {', '.join(sorted(REGISTRY))}"
        )
    if name in {"emt", "lj"}:
        return REGISTRY[name](**kwargs)
    return REGISTRY[name](device=device, **kwargs)


def list_models() -> list[str]:
    return sorted(REGISTRY.keys())
