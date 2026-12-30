"""Unified calculator registry for reference baselines and pretrained uMLIPs."""

from __future__ import annotations

import importlib
import importlib.util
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
        calc = ORBCalculator(orbff, atoms_adapter=atoms_adapter, device=device)
    else:
        calc = ORBCalculator(loaded, device=device)

    if getattr(calc, "expects_charge_and_spin", False):
        return _DefaultChargeSpinCalculator(calc)
    return calc


class _DefaultChargeSpinCalculator(Calculator):
    """Thin ASE wrapper injecting neutral charge=0 and parity-valid spin=1/2 when absent."""

    def __init__(self, inner: Calculator):
        super().__init__()
        self._inner = inner
        self.implemented_properties = list(getattr(inner, "implemented_properties", ["energy", "forces"]))

    def calculate(self, atoms=None, properties=("energy", "forces"), system_changes=None):
        a = atoms.copy()
        a.info.setdefault("charge", 0)
        if "spin" not in a.info:
            n_elec = int(sum(a.get_atomic_numbers())) - int(a.info["charge"])
            a.info["spin"] = 1 if (n_elec % 2 == 0) else 2
        self._inner.calculate(a, properties=properties)
        self.results = dict(self._inner.results)
        self.atoms = atoms.copy()


def _load_upet(model_name: str = "pet-mad-s", version: str = "latest", device: str = "cpu", **kwargs) -> Calculator:
    try:
        from upet.ase import UPETCalculator
    except ImportError as exc:
        raise ImportError(
            "upet is not installed. Run: uv pip install upet"
        ) from exc
    if "checkpoint_path" not in kwargs:
        hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
        matches = sorted(hf_home.glob(f"**/models/{model_name}-*.ckpt"))
        if matches:
            return UPETCalculator(checkpoint_path=str(matches[-1]), device=device, **kwargs)
    return UPETCalculator(model=model_name, version=version, device=device, **kwargs)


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
    "orbmol-v2": lambda **kw: _load_orb("orbmol_v2", **kw),
    "sevennet-0": lambda **kw: _load_sevennet("7net-0", **kw),
    "sevennet-mf-ompa": lambda **kw: _load_sevennet("7net-mf-ompa", modal="mpa", **kw),
    "chgnet": _load_chgnet,
    "mattersim-1m": lambda **kw: _load_mattersim("MatterSim-v1.0.0-1M.pth", **kw),
    "mattersim-5m": lambda **kw: _load_mattersim("MatterSim-v1.0.0-5M.pth", **kw),
    "pet-mad-s": lambda **kw: _load_upet("pet-mad-s", **kw),
    "pet-mad-xs": lambda **kw: _load_upet("pet-mad-xs", **kw),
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


def load_custom_calculator(spec: str, device: str = "cpu") -> tuple[str, Calculator]:
    """Load a user-provided ASE Calculator from '[name=]module.path:factory' or '[name=]file.py:factory'.

    The factory callable may accept a 'device' keyword argument or take no arguments.
    If the attribute is already an ASE Calculator instance, it is returned directly.
    """
    if "=" in spec:
        custom_name, target = spec.split("=", 1)
        custom_name = custom_name.strip()
    else:
        custom_name = None
        target = spec

    if ":" not in target:
        raise ValueError(
            f"Invalid --calc spec '{spec}'. Expected '[name=]module.path:factory' or '[name=]path/to/file.py:factory'."
        )
    mod_or_path, attr_name = target.rsplit(":", 1)
    mod_or_path = mod_or_path.strip()
    attr_name = attr_name.strip()

    file_candidate = Path(mod_or_path)
    if mod_or_path.endswith(".py") or file_candidate.is_file():
        if not file_candidate.is_file():
            raise FileNotFoundError(f"Custom calculator file not found: {file_candidate}")
        mod_spec = importlib.util.spec_from_file_location("_mlip_fuzz_custom_calc", str(file_candidate))
        if mod_spec is None or mod_spec.loader is None:
            raise ImportError(f"Could not load Python module from {file_candidate}")
        module = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(module)
        default_name = f"{file_candidate.stem}:{attr_name}"
    else:
        module = importlib.import_module(mod_or_path)
        default_name = f"{mod_or_path.split('.')[-1]}:{attr_name}"

    obj = getattr(module, attr_name)
    if isinstance(obj, Calculator):
        calc = obj
    elif callable(obj):
        sig = inspect.signature(obj)
        if "device" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        ):
            calc = obj(device=device)
        else:
            calc = obj()
    else:
        raise TypeError(f"Target '{target}' must be an ASE Calculator or callable factory, got {type(obj)}")

    if not isinstance(calc, Calculator):
        raise TypeError(f"Factory '{target}' did not return an ASE Calculator (got {type(calc)})")

    return (custom_name or default_name), calc


def list_models() -> list[str]:
    return sorted(REGISTRY.keys())
