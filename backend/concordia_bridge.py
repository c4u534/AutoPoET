"""Zero-float bridge linking AutoPoET to the sealed Concordia native core."""

from __future__ import annotations

import ctypes
import hashlib
import json
import mmap
import os
import struct
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CONCORDIA_ROOT = REPO_ROOT / "native" / "Antigravity_Concordia_Resources"
CYTHON_DIR = CONCORDIA_ROOT / "cython_ext"
RUST_SO_PATH = CONCORDIA_ROOT / "rust_core" / "target" / "release" / "libconcordia_rs.so"
WASM_PATH = (
    CONCORDIA_ROOT
    / "rust_core"
    / "target"
    / "wasm32-unknown-unknown"
    / "release"
    / "concordia_rs.wasm"
)
MANIFEST_PATH = CONCORDIA_ROOT / "SESSION_MANIFEST.json"

_REG64_FMT = "<QQQQBBBBBBBBqqq"
_REG64_SIZE = 64
assert struct.calcsize(_REG64_FMT) == _REG64_SIZE

_SKIP_DIRS = {"target", "__pycache__", "build", ".git", "wasm"}
_SKIP_SUFFIX = (".elf", ".so", ".a", ".class", ".o", ".pyc", ".zip", ".c.bak")
_SKIP_FILES = {"SESSION_MANIFEST.json"}
_SKIP_PREFIX = ("cython_ext/concordia_cy.c", "cython_ext/build")


class ConcordiaReg64(ctypes.Structure):
    _fields_ = [
        ("slot_id", ctypes.c_uint64),
        ("va48", ctypes.c_uint64),
        ("m61_hash", ctypes.c_uint64),
        ("parity_cw72_lo", ctypes.c_uint64),
        ("parity_cw72_hi", ctypes.c_uint8),
        ("belnap_state", ctypes.c_uint8),
        ("simplex_vertex", ctypes.c_uint8),
        ("cubesphere_face", ctypes.c_uint8),
        ("mersenne_tier", ctypes.c_uint8),
        ("e_lead", ctypes.c_uint8),
        ("e_trail", ctypes.c_uint8),
        ("tau_verdict", ctypes.c_uint8),
        ("lattice_xyz", ctypes.c_int64 * 3),
    ]


assert ctypes.sizeof(ConcordiaReg64) == _REG64_SIZE

_ENGINE_CACHE: tuple[str, Any] | None = None


def _load_engine() -> tuple[str, Any]:
    global _ENGINE_CACHE
    if _ENGINE_CACHE is not None:
        return _ENGINE_CACHE

    cy_str = str(CYTHON_DIR)
    if cy_str not in sys.path:
        sys.path.insert(0, cy_str)
    try:
        import concordia_cy  # type: ignore

        _ENGINE_CACHE = ("cython_nogil", concordia_cy)
        return _ENGINE_CACHE
    except ImportError:
        pass

    if RUST_SO_PATH.exists():
        lib = ctypes.CDLL(str(RUST_SO_PATH))
        lib.concordia_reset_pool.argtypes = []
        lib.concordia_reset_pool.restype = None
        lib.concordia_process_slot.argtypes = [
            ctypes.c_uint64,
            ctypes.c_uint32,
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.POINTER(ConcordiaReg64),
        ]
        lib.concordia_process_slot.restype = ctypes.c_uint8
        lib.concordia_process_batch_mt.argtypes = [
            ctypes.POINTER(ConcordiaReg64),
            ctypes.c_size_t,
            ctypes.c_uint64,
            ctypes.c_uint32,
            ctypes.c_uint8,
            ctypes.c_size_t,
        ]
        lib.concordia_process_batch_mt.restype = ctypes.c_size_t
        _ENGINE_CACHE = ("ctypes_native", lib)
        return _ENGINE_CACHE

    raise RuntimeError(
        "Neither Cython concordia_cy nor libconcordia_rs.so is built under "
        f"{CONCORDIA_ROOT}. Build the native core before invoking concordia_bridge."
    )


def _unpack_reg64(buf: mmap.mmap | bytearray | bytes, index: int = 0) -> dict[str, Any]:
    offset = index * _REG64_SIZE
    (
        slot_id,
        va48,
        m61_hash,
        parity_cw72_lo,
        parity_cw72_hi,
        belnap_state,
        simplex_vertex,
        cubesphere_face,
        mersenne_tier,
        e_lead,
        e_trail,
        tau_verdict,
        lx,
        ly,
        lz,
    ) = struct.unpack_from(_REG64_FMT, buf, offset)
    return {
        "slot_id": slot_id,
        "va48": va48,
        "va48_hex": hex(va48),
        "m61_hash": m61_hash,
        "parity_cw72_lo": parity_cw72_lo,
        "parity_cw72_hi": parity_cw72_hi,
        "belnap_state": belnap_state,
        "simplex_vertex": simplex_vertex,
        "cubesphere_face": cubesphere_face,
        "mersenne_tier": mersenne_tier,
        "e_lead": e_lead,
        "e_trail": e_trail,
        "tau_verdict": tau_verdict,
        "lattice_xyz": [lx, ly, lz],
    }


def _compute_manifest_snapshot() -> dict[str, Any]:
    files: dict[str, dict[str, Any]] = {}
    for root, dirs, filenames in os.walk(CONCORDIA_ROOT):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for fname in filenames:
            full = Path(root) / fname
            rel = full.relative_to(CONCORDIA_ROOT).as_posix()
            if (
                fname in _SKIP_FILES
                or rel.endswith(_SKIP_SUFFIX)
                or rel.startswith(_SKIP_PREFIX)
            ):
                continue
            data = full.read_bytes()
            files[rel] = {
                "bytes": len(data),
                "sha512": hashlib.sha512(data).hexdigest(),
            }
    sorted_files = dict(sorted(files.items()))
    lines = "".join(
        f"{p}:{v['bytes']}:{v['sha512']}\n" for p, v in sorted_files.items()
    )
    return {
        "workspace_name": CONCORDIA_ROOT.name,
        "file_count": len(sorted_files),
        "root_sha512": hashlib.sha512(lines.encode("utf-8")).hexdigest(),
        "files": sorted_files,
    }


def get_manifest_status() -> dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {
            "status": "MISSING_MANIFEST",
            "verified": False,
            "file_count": 0,
            "root_sha512": "",
            "workspace": str(CONCORDIA_ROOT),
        }
    expected = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    actual = _compute_manifest_snapshot()
    verified = expected == actual
    return {
        "status": "EXACT_ZERO_FLOAT" if verified else "MANIFEST_MISMATCH",
        "verified": verified,
        "file_count": actual["file_count"],
        "root_sha512": actual["root_sha512"],
        "expected_root_sha512": expected.get("root_sha512", ""),
        "workspace": str(CONCORDIA_ROOT),
        "wasm_present": WASM_PATH.exists(),
        "wasm_bytes": WASM_PATH.stat().st_size if WASM_PATH.exists() else 0,
    }


def execute_slot(
    seed: int = 0xCAFE_BABE_1337_0001,
    gate_mask: int = 0x02,
    ba: int = 2,
    bb: int = 1,
    tier: int = 3,
    *,
    reset_pool: bool = True,
) -> dict[str, Any]:
    if not (0 <= seed < (1 << 64)):
        raise ValueError("seed must be an unsigned 64-bit integer")
    if not (0 <= gate_mask < (1 << 32)):
        raise ValueError("gate_mask must be an unsigned 32-bit integer")
    if not (0 <= ba <= 3 and 0 <= bb <= 3):
        raise ValueError("ba and bb must be Belnap 2-bit values in 0..3")
    if not (0 <= tier <= 6):
        raise ValueError("tier must be a Mersenne ladder index in 0..6")

    mode, engine = _load_engine()
    if mode == "cython_nogil":
        mm = mmap.mmap(-1, _REG64_SIZE)
        try:
            if reset_pool:
                engine.reset_pool()
            tau = int(engine.process_slot_mmap(mm, 0, seed, gate_mask, ba, bb, tier))
            reg = _unpack_reg64(mm, 0)
        finally:
            mm.close()
        reg["tau_return"] = tau
        reg["engine_mode"] = mode
        return reg

    if reset_pool:
        engine.concordia_reset_pool()
    reg_struct = ConcordiaReg64()
    tau = int(
        engine.concordia_process_slot(
            seed, gate_mask, ba, bb, tier, ctypes.byref(reg_struct)
        )
    )
    return {
        "slot_id": int(reg_struct.slot_id),
        "va48": int(reg_struct.va48),
        "va48_hex": hex(reg_struct.va48),
        "m61_hash": int(reg_struct.m61_hash),
        "parity_cw72_lo": int(reg_struct.parity_cw72_lo),
        "parity_cw72_hi": int(reg_struct.parity_cw72_hi),
        "belnap_state": int(reg_struct.belnap_state),
        "simplex_vertex": int(reg_struct.simplex_vertex),
        "cubesphere_face": int(reg_struct.cubesphere_face),
        "mersenne_tier": int(reg_struct.mersenne_tier),
        "e_lead": int(reg_struct.e_lead),
        "e_trail": int(reg_struct.e_trail),
        "tau_verdict": int(reg_struct.tau_verdict),
        "lattice_xyz": [int(v) for v in reg_struct.lattice_xyz],
        "tau_return": tau,
        "engine_mode": mode,
    }


def execute_batch_mt(
    count: int = 64,
    seed_base: int = 0xCAFE_BABE_1337_0001,
    gate_mask: int = 0x02,
    tier: int = 3,
    num_threads: int = 4,
    *,
    reset_pool: bool = True,
) -> dict[str, Any]:
    if count < 1 or count > 512:
        raise ValueError("count must be between 1 and 512")
    if num_threads < 1 or num_threads > 16:
        raise ValueError("num_threads must be between 1 and 16")
    if not (0 <= seed_base < (1 << 64)):
        raise ValueError("seed_base must be an unsigned 64-bit integer")
    if not (0 <= gate_mask < (1 << 32)):
        raise ValueError("gate_mask must be an unsigned 32-bit integer")
    if not (0 <= tier <= 6):
        raise ValueError("tier must be a Mersenne ladder index in 0..6")

    mode, engine = _load_engine()
    if mode == "cython_nogil":
        mm = mmap.mmap(-1, count * _REG64_SIZE)
        try:
            if reset_pool:
                engine.reset_pool()
            ok_count = int(
                engine.process_mmap_buffer_mt(
                    mm, count, seed_base, gate_mask, tier, num_threads
                )
            )
            registers = [_unpack_reg64(mm, i) for i in range(count)]
        finally:
            mm.close()
    else:
        if reset_pool:
            engine.concordia_reset_pool()
        arr = (ConcordiaReg64 * count)()
        ok_count = int(
            engine.concordia_process_batch_mt(
                arr, count, seed_base, gate_mask, tier, num_threads
            )
        )
        registers = [
            {
                "slot_id": int(r.slot_id),
                "va48": int(r.va48),
                "va48_hex": hex(r.va48),
                "m61_hash": int(r.m61_hash),
                "parity_cw72_lo": int(r.parity_cw72_lo),
                "parity_cw72_hi": int(r.parity_cw72_hi),
                "belnap_state": int(r.belnap_state),
                "simplex_vertex": int(r.simplex_vertex),
                "cubesphere_face": int(r.cubesphere_face),
                "mersenne_tier": int(r.mersenne_tier),
                "e_lead": int(r.e_lead),
                "e_trail": int(r.e_trail),
                "tau_verdict": int(r.tau_verdict),
                "lattice_xyz": [int(v) for v in r.lattice_xyz],
            }
            for r in arr
        ]

    unique_slots = len({r["slot_id"] for r in registers})
    parity_ok = sum(1 for r in registers if (r["e_lead"] ^ r["e_trail"]) == 1)
    return {
        "status": "EXACT_ZERO_FLOAT" if ok_count == count else "PARTIAL",
        "engine_mode": mode,
        "count": count,
        "num_threads": num_threads,
        "ok_count": ok_count,
        "unique_slots": unique_slots,
        "parity_ok": parity_ok,
        "sample_head": registers[:4],
    }


def get_nest_census() -> dict[str, Any]:
    nest_path = REPO_ROOT / "2026-11-16-launch" / "nest" / "nest.json"
    if not nest_path.exists():
        return {"present": False}
    data = json.loads(nest_path.read_text(encoding="utf-8"))
    berths_dir = nest_path.parent / "berths"
    berth_files = sorted(p.name for p in berths_dir.glob("*.md")) if berths_dir.exists() else []
    return {
        "present": True,
        "built": data.get("built"),
        "census": data.get("census", {}),
        "nests": [
            {
                "nest": n.get("nest"),
                "berths": n.get("berths"),
                "occupied_count": len(n.get("occupied", [])),
                "open_berths": n.get("open_berths"),
            }
            for n in data.get("nests", [])
        ],
        "sidecar_count": len(data.get("sidecar", {}).get("berths", [])),
        "berth_files": berth_files,
    }


def get_construct_graph_summary() -> dict[str, Any]:
    constructs_path = REPO_ROOT / "2026-11-16-launch" / "graphmap" / "constructs.json"
    entrusted_path = REPO_ROOT / "2026-11-16-launch" / "graphmap" / "entrusted-all.json"
    summary: dict[str, Any] = {"present": constructs_path.exists()}
    if constructs_path.exists():
        constructs = json.loads(constructs_path.read_text(encoding="utf-8"))
        summary["constructs_stats"] = constructs.get("stats", {})
        summary["constructs_graph"] = constructs.get("graph", {})
    if entrusted_path.exists():
        entrusted = json.loads(entrusted_path.read_text(encoding="utf-8"))
        summary["entrusted_stats"] = entrusted.get("stats", {})
    return summary
