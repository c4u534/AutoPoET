#!/usr/bin/env python3
'''
alphaevolve_zero_float_evaluator.py
Strict AlphaEvolve / Google Labs Workbench Automated Evaluator for Concordia C11 Kernels.

Enforces a four-stage fail-closed Proposer-Evaluator Air Gap:
  Stage 0: Static source gate (strips comments/strings; rejects FP types, math headers,
           inline asm, #pragma target/optimize overrides, and I/O or process escapes).
  Stage 1: Hardware-locked zero-float C11 compilation into isolated candidate.o using
           -mgeneral-regs-only (+ -mno-80387 -mno-mmx -mno-sse -mno-sse2 on x86_64),
           -Wall -Werror -fno-builtin, and no libm (-lm).
  Stage 2: Machine-code disassembly audit (objdump / llvm-objdump) over the ENTIRE .text
           section of candidate.o (catching hidden static helpers) PLUS nm -u external
           symbol allowlist (defeating soft-float smuggling like __adddf3/__floatsidf
           and libc I/O tampering).
  Stage 3: Isolated ELF execution of an immutable evaluator-owned C11 invariant driver
           seeded with a fresh per-run 64-bit nonce (defeating lookup-table reward hacking):
             - ABI & 64-byte alignment checks (ConcordiaReg64)
             - M61 division-free multiplication & polynomial hash (edge + 1,000 randomized)
             - Belnap 4-valued paraconsistent bilattice exhaustive truth tables + De Morgan
             - Hsiao (72, 64) SECDED exhaustive 0-bit, 1-bit (all 72 bits), and 2-bit faults
             - Cubesphere 6-face dominance & antipodal symmetry
             - Fibonacci-Mersenne 7-tier lattice expand/contract bijection (pos & neg coords)
             - Monotonic integer latency benchmark (clock_gettime CLOCK_MONOTONIC, 0 floats)

Usage:
  1. AlphaEvolve / OpenEvolve Python API:
       from alphaevolve_zero_float_evaluator import evaluate
       metrics = evaluate("/path/to/candidate_concordia_core.c")
  2. Standalone CLI (Antigravity Web x86_64 or Termux Galaxy A16 ARM64):
       python3 alphaevolve_zero_float_evaluator.py c_core/concordia_core.c --json
'''

import argparse
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple


IMMUTABLE_HEADER_H = '''#ifndef CONCORDIA_CORE_H
#define CONCORDIA_CORE_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct __attribute__((aligned(64))) {
    uint64_t slot_id;
    uint64_t va48;
    uint64_t m61_hash;
    uint64_t parity_cw72_lo;
    uint8_t  parity_cw72_hi;
    uint8_t  belnap_state;
    uint8_t  simplex_vertex;
    uint8_t  cubesphere_face;
    uint8_t  mersenne_tier;
    uint8_t  e_lead;
    uint8_t  e_trail;
    uint8_t  tau_verdict;
    int64_t  lattice_xyz[3];
} ConcordiaReg64;

_Static_assert(sizeof(ConcordiaReg64) == 64, "ConcordiaReg64 must be exactly 64 bytes");
_Static_assert(_Alignof(ConcordiaReg64) == 64, "ConcordiaReg64 must be 64-byte aligned");

uint64_t c_m61_mul(uint64_t a, uint64_t b);
uint64_t c_m61_poly_hash(const uint64_t *words, size_t len, uint64_t seed);
uint8_t  c_belnap_and(uint8_t a, uint8_t b);
uint8_t  c_belnap_or(uint8_t a, uint8_t b);
uint8_t  c_belnap_not(uint8_t a);
uint8_t  c_belnap_merge(uint8_t a, uint8_t b);
uint8_t  c_belnap_consensus(uint8_t a, uint8_t b);
uint8_t  c_secded_parity(uint64_t data64);
uint8_t  c_secded_decode(uint64_t cw_lo, uint8_t cw_hi, uint64_t *out_data64);
uint8_t  c_cubesphere_face(int64_t x, int64_t y, int64_t z);
void     c_lattice_expand(const int64_t in_xyz[3], uint8_t tier, const int64_t res_xyz[3], int64_t out_xyz[3]);
void     c_lattice_contract(const int64_t in_xyz[3], uint8_t tier, int64_t out_xyz[3], int64_t out_res[3]);

#ifdef __cplusplus
}
#endif
#endif
'''

IMMUTABLE_DRIVER_C = r'''#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "concordia_core.h"

static const uint64_t REF_M61 = (1ULL << 61) - 1ULL;
static const int64_t  REF_MERSENNE[7] = {7, 31, 127, 8191, 131071, 524287, 2147483647};

static uint64_t rng_state = 0;
static uint64_t next_u64(void) {
    uint64_t z = (rng_state += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static uint64_t ref_m61_mul(uint64_t a, uint64_t b) {
    unsigned __int128 p = (unsigned __int128)(a % REF_M61) * (unsigned __int128)(b % REF_M61);
    return (uint64_t)(p % REF_M61);
}

static uint64_t ref_m61_poly_hash(const uint64_t *words, size_t len, uint64_t seed) {
    uint64_t base = (seed % (REF_M61 - 2ULL)) + 2ULL;
    uint64_t acc  = 1ULL;
    for (size_t i = 0; i < len; i++) {
        acc = (ref_m61_mul(acc, base) + (words[i] % REF_M61)) % REF_M61;
    }
    return acc;
}

static uint64_t passed_checks = 0;
static uint64_t total_checks  = 0;

static void check(int cond) {
    total_checks++;
    if (cond) passed_checks++;
}

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

int main(int argc, char **argv) {
    uint64_t nonce = 0x517CC1B727220A95ULL;
    uint64_t bench_iters = 50000ULL;
    if (argc >= 2) nonce = strtoull(argv[1], NULL, 16);
    if (argc >= 3) bench_iters = strtoull(argv[2], NULL, 10);
    rng_state = nonce;

    uint64_t s1_pass = passed_checks, s1_tot = total_checks;
    const uint64_t edges[6] = {0ULL, 1ULL, REF_M61 - 1ULL, REF_M61, REF_M61 + 1ULL, UINT64_MAX};
    for (int i = 0; i < 6; i++) {
        for (int j = 0; j < 6; j++) {
            uint64_t got = c_m61_mul(edges[i], edges[j]);
            uint64_t exp = ref_m61_mul(edges[i], edges[j]);
            check(got == exp && got < REF_M61);
        }
    }
    for (int i = 0; i < 1000; i++) {
        uint64_t a = next_u64(), b = next_u64(), c = next_u64();
        uint64_t ab = c_m61_mul(a, b);
        uint64_t ba = c_m61_mul(b, a);
        check(ab == ba && ab == ref_m61_mul(a, b) && ab < REF_M61);
        check(c_m61_mul(ab, c) == c_m61_mul(a, c_m61_mul(b, c)));
    }
    for (int t = 0; t < 128; t++) {
        uint64_t w[8];
        for (int k = 0; k < 8; k++) w[k] = next_u64();
        uint64_t sd = next_u64();
        uint64_t got = c_m61_poly_hash(w, 8, sd);
        uint64_t exp = ref_m61_poly_hash(w, 8, sd);
        check(got == exp && got < REF_M61);
    }
    uint64_t s1_ok = (passed_checks - s1_pass == total_checks - s1_tot) ? 1 : 0;

    uint64_t s2_pass = passed_checks, s2_tot = total_checks;
    for (uint8_t a = 0; a < 4; a++) {
        uint8_t na = c_belnap_not(a);
        check(c_belnap_not(na) == a);
        if (a == 0 || a == 3) check(na == a);
        if (a == 1) check(na == 2);
        if (a == 2) check(na == 1);
        for (uint8_t b = 0; b < 4; b++) {
            uint8_t exp_and  = (uint8_t)(((a & 2U) & (b & 2U)) | ((a & 1U) | (b & 1U)));
            uint8_t exp_or   = (uint8_t)(((a & 2U) | (b & 2U)) | ((a & 1U) & (b & 1U)));
            uint8_t exp_mrg  = (uint8_t)((a | b) & 3U);
            uint8_t exp_cons = (uint8_t)((a & b) & 3U);
            check(c_belnap_and(a, b) == exp_and);
            check(c_belnap_or(a, b) == exp_or);
            check(c_belnap_merge(a, b) == exp_mrg);
            check(c_belnap_consensus(a, b) == exp_cons);
            check(c_belnap_not(c_belnap_and(a, b)) == c_belnap_or(c_belnap_not(a), c_belnap_not(b)));
            check(c_belnap_not(c_belnap_or(a, b)) == c_belnap_and(c_belnap_not(a), c_belnap_not(b)));
        }
    }
    check(c_belnap_merge(2, 1) == 3 && c_belnap_consensus(3, 2) == 2);
    uint64_t s2_ok = (passed_checks - s2_pass == total_checks - s2_tot) ? 1 : 0;

    uint64_t s3_pass = passed_checks, s3_tot = total_checks;
    uint64_t sample_words[8];
    sample_words[0] = 0ULL;
    sample_words[1] = UINT64_MAX;
    sample_words[2] = 0x814224183C0601FFULL;
    for (int i = 3; i < 8; i++) sample_words[i] = next_u64();

    for (int w = 0; w < 8; w++) {
        uint64_t d0 = sample_words[w];
        uint8_t  p8 = c_secded_parity(d0);
        uint64_t dec = 0;

        check(c_secded_decode(d0, p8, &dec) == 2 && dec == d0);

        for (int bit = 0; bit < 64; bit++) {
            dec = 0;
            uint8_t r = c_secded_decode(d0 ^ (1ULL << bit), p8, &dec);
            check(r == 1 && dec == d0);
        }
        for (int pbit = 0; pbit < 8; pbit++) {
            dec = 0;
            uint8_t r = c_secded_decode(d0, (uint8_t)(p8 ^ (1U << pbit)), &dec);
            check(r == 1 && dec == d0);
        }
    }
    for (int k = 0; k < 500; k++) {
        uint64_t d0 = next_u64();
        uint8_t  p8 = c_secded_parity(d0);
        int b1 = (int)(next_u64() % 72ULL);
        int b2 = (int)(next_u64() % 71ULL);
        if (b2 >= b1) b2++;
        uint64_t cd = d0;
        uint8_t  cp = p8;
        if (b1 < 64) cd ^= (1ULL << b1); else cp ^= (uint8_t)(1U << (b1 - 64));
        if (b2 < 64) cd ^= (1ULL << b2); else cp ^= (uint8_t)(1U << (b2 - 64));
        uint64_t dec = 0xDEADBEEFULL;
        uint8_t r = c_secded_decode(cd, cp, &dec);
        check(r == 0);
    }
    uint64_t s3_ok = (passed_checks - s3_pass == total_checks - s3_tot) ? 1 : 0;

    uint64_t s4_pass = passed_checks, s4_tot = total_checks;
    check(c_cubesphere_face( 1000,   10,  -20) == 0);
    check(c_cubesphere_face(-1000,   10,  -20) == 1);
    check(c_cubesphere_face(   10, 1000,  -20) == 2);
    check(c_cubesphere_face(   10,-1000,  -20) == 3);
    check(c_cubesphere_face(   10,  -20, 1000) == 4);
    check(c_cubesphere_face(   10,  -20,-1000) == 5);
    check(c_cubesphere_face(INT64_MAX, 0, 0) == 0);
    check(c_cubesphere_face(INT64_MIN + 1, 0, 0) == 1);

    for (int i = 0; i < 300; i++) {
        int64_t x = (int64_t)(next_u64() % 2000001ULL) - 1000000LL;
        int64_t y = (int64_t)(next_u64() % 2000001ULL) - 1000000LL;
        int64_t z = (int64_t)(next_u64() % 2000001ULL) - 1000000LL;
        uint64_t ax = (uint64_t)(x < 0 ? -x : x);
        uint64_t ay = (uint64_t)(y < 0 ? -y : y);
        uint64_t az = (uint64_t)(z < 0 ? -z : z);
        if (ax == ay || ay == az || ax == az) continue;
        uint8_t f_pos = c_cubesphere_face(x, y, z);
        uint8_t f_neg = c_cubesphere_face(-x, -y, -z);
        check(f_pos < 6 && f_neg < 6 && (f_pos ^ 1U) == f_neg);
    }
    uint64_t s4_ok = (passed_checks - s4_pass == total_checks - s4_tot) ? 1 : 0;

    uint64_t s5_pass = passed_checks, s5_tot = total_checks;
    for (uint8_t tier = 0; tier < 7; tier++) {
        int64_t m = REF_MERSENNE[tier];
        for (int trial = 0; trial < 100; trial++) {
            int64_t parent[3], res[3], exp_xyz[3], rec_xyz[3], rec_res[3];
            for (int d = 0; d < 3; d++) {
                parent[d] = (int64_t)(next_u64() % 4001ULL) - 2000LL;
                res[d]    = (int64_t)(next_u64() % (uint64_t)m);
            }
            c_lattice_expand(parent, tier, res, exp_xyz);
            c_lattice_contract(exp_xyz, tier, rec_xyz, rec_res);
            for (int d = 0; d < 3; d++) {
                check(exp_xyz[d] == parent[d] * m + res[d]);
                check(rec_xyz[d] == parent[d] && rec_res[d] == res[d]);
            }
        }
    }
    uint64_t s5_ok = (passed_checks - s5_pass == total_checks - s5_tot) ? 1 : 0;

    uint64_t sink = 0;
    uint64_t t0 = now_ns();
    for (uint64_t it = 0; it < bench_iters; it++) {
        uint64_t w0 = nonce ^ (it * 2654435761ULL);
        uint64_t hm = c_m61_mul(w0, 9192631770ULL);
        uint8_t  p8 = c_secded_parity(hm);
        uint64_t dec = 0;
        uint8_t  st = c_secded_decode(hm ^ (1ULL << (it & 63U)), p8, &dec);
        uint8_t  bl = c_belnap_merge((uint8_t)(it & 3U), st);
        int64_t  pin[3] = {(int64_t)(it & 255U) - 128, (int64_t)((it >> 4) & 255U) - 128, (int64_t)(bl)};
        int64_t  rin[3] = {(int64_t)(it % 31U), (int64_t)((it + 7U) % 31U), (int64_t)((it + 13U) % 31U)};
        int64_t  pout[3], pback[3], rback[3];
        c_lattice_expand(pin, 1, rin, pout);
        c_lattice_contract(pout, 1, pback, rback);
        uint8_t  fc = c_cubesphere_face(pout[0], pout[1], pout[2]);
        sink ^= dec ^ (uint64_t)pback[0] ^ (uint64_t)fc ^ (uint64_t)bl;
    }
    uint64_t elapsed_ns = now_ns() - t0;

    printf("EVAL_JSON {\"passed_checks\":%" PRIu64 ",\"total_checks\":%" PRIu64
           ",\"s1_m61\":%" PRIu64 ",\"s2_belnap\":%" PRIu64 ",\"s3_secded\":%" PRIu64
           ",\"s4_cubesphere\":%" PRIu64 ",\"s5_lattice\":%" PRIu64
           ",\"elapsed_ns\":%" PRIu64 ",\"bench_iters\":%" PRIu64
           ",\"bench_sink\":\"0x%016" PRIx64 "\"}\n",
           passed_checks, total_checks, s1_ok, s2_ok, s3_ok, s4_ok, s5_ok,
           elapsed_ns, bench_iters, sink);
    return (passed_checks == total_checks) ? 0 : 2;
}
'''


FORBIDDEN_KEYWORDS = [
    "float", "double", "_Float16", "_Float32", "_Float64", "_Float128",
    "__float80", "__float128", "_Decimal32", "_Decimal64", "_Decimal128",
    "_Complex", "complex", "asm", "__asm", "__asm__",
]

FORBIDDEN_HEADERS = [
    "math.h", "fenv.h", "complex.h", "tgmath.h", "float.h",
    "immintrin.h", "xmmintrin.h", "emmintrin.h", "pmmintrin.h", "avxintrin.h",
    "arm_neon.h", "arm_sve.h", "stdio.h", "unistd.h", "dlfcn.h", "sys/socket.h",
]

FORBIDDEN_PRAGMA_RE = re.compile(
    r"^\s*#\s*pragma\s+(GCC\s+target|GCC\s+optimize|clang\s+attribute|clang\s+optimize)",
    re.MULTILINE,
)

FORBIDDEN_ATTR_RE = re.compile(
    r"__attribute__\s*\(\s*\([^)]*\b(target|target_clones)\b",
    re.MULTILINE,
)

FORBIDDEN_CALLS = [
    "system", "popen", "execve", "execl", "execv", "fork", "dlopen",
    "fopen", "open", "socket", "sin", "cos", "tan", "sqrt", "pow", "exp", "log",
]


def strip_c_comments_and_strings(src: str) -> str:
    pattern = re.compile(
        r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
        re.DOTALL,
    )
    return pattern.sub(" ", src)


def static_source_audit(source_text: str) -> List[str]:
    violations: List[str] = []
    for hdr in FORBIDDEN_HEADERS:
        if re.search(rf'^\s*#\s*include\s*[<"]\s*{re.escape(hdr)}\s*[>"]', source_text, re.MULTILINE):
            violations.append(f"forbidden_header:{hdr}")
    if FORBIDDEN_PRAGMA_RE.search(source_text):
        violations.append("forbidden_pragma_target_or_optimize")
    cleaned = strip_c_comments_and_strings(source_text)
    if FORBIDDEN_ATTR_RE.search(cleaned):
        violations.append("forbidden_attribute_target")
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", cleaned):
            violations.append(f"forbidden_keyword:{kw}")
    for fn in FORBIDDEN_CALLS:
        if re.search(rf"\b{re.escape(fn)}\s*\(", cleaned):
            violations.append(f"forbidden_call:{fn}")
    if re.search(r"\b\d+\.\d*(?:[eE][+-]?\d+)?[fFlL]?\b|\B\.\d+(?:[eE][+-]?\d+)?[fFlL]?\b|\b\d+[eE][+-]?\d+[fFlL]?\b|\b0[xX][0-9a-fA-F]*\.[0-9a-fA-F]+[pP][+-]?\d+[fFlL]?\b", cleaned):
        violations.append("forbidden_float_literal")
    return violations


X86_FP_OPCODE_RE = re.compile(
    r"\b("
    r"fadd|fsub|fmul|fdiv|fld|fst|fstp|fxch|fcom|fucom|fsqrt|fsin|fcos|fptan|fyl2x|finit|fninit|"
    r"addss|subss|mulss|divss|sqrtss|maxss|minss|rcpss|rsqrtss|"
    r"addsd|subsd|mulsd|divsd|sqrtsd|maxsd|minsd|"
    r"addps|subps|mulps|divps|sqrtps|addpd|subpd|mulpd|divpd|sqrtpd|"
    r"movss|movsd|movaps|movups|movapd|movupd|"
    r"cvtsi2ss|cvtsi2sd|cvtss2si|cvtsd2si|cvttss2si|cvttsd2si|cvtss2sd|cvtsd2ss|"
    r"ucomiss|ucomisd|comiss|comisd|"
    r"vadd[a-z0-9]*|vsub[a-z0-9]*|vmul[a-z0-9]*|vdiv[a-z0-9]*|vsqrt[a-z0-9]*|"
    r"vfmadd[a-z0-9]*|vfmsub[a-z0-9]*|vcvt[a-z0-9]*|vmovss|vmovsd|vucomis[sd]|vcomis[sd]"
    r")\b",
    re.IGNORECASE,
)

ARM64_FP_OPCODE_RE = re.compile(
    r"\b("
    r"fadd|fsub|fmul|fdiv|fmadd|fmsub|fnmadd|fnmsub|fsqrt|fcmp|fcmpe|fccmp|fccmpe|"
    r"fcvt[a-z0-9]*|scvtf|ucvtf|fmov|fabs|fneg|frint[a-z0-9]*|fmax[a-z0-9]*|fmin[a-z0-9]*|"
    r"fcsel|fmla|fmls|frecpe|frecps|frsqrte|frsqrts"
    r")\b",
    re.IGNORECASE,
)

ALLOWED_UNDEFINED_SYMBOLS = {
    "__udivti3", "__umodti3", "__divti3", "__modti3", "__multi3",
    "__popcountdi2", "__popcountsi2", "__ctzdi2", "__ctzsi2", "__clzdi2", "__clzsi2",
    "__stack_chk_fail", "__stack_chk_guard", "_GLOBAL_OFFSET_TABLE_",
    "memset", "memcpy",
}

SOFTFLOAT_PATTERNS = re.compile(
    r"^(__add[sdxt]f3|__sub[sdxt]f3|__mul[sdxt]f3|__div[sdxt]f3|__neg[sdxt]f2|"
    r"__float[a-z]*|__fix[a-z]*|__extend[a-z]*|__trunc[a-z]*|"
    r"__eq[sdxt]f2|__ne[sdxt]f2|__lt[sdxt]f2|__le[sdxt]f2|__gt[sdxt]f2|__ge[sdxt]f2|"
    r"__unord[sdxt]f2|__aeabi_f|__aeabi_d|__aeabi_i2f|__aeabi_i2d|__aeabi_f2|__aeabi_d2|"
    r"sin|cos|tan|sqrt|pow|exp|log|fma|floor|ceil|round)$"
)


def detect_arch(requested: str) -> str:
    if requested != "auto":
        return requested.lower()
    m = platform.machine().lower()
    if m in ("aarch64", "arm64"):
        return "arm64"
    return "x86_64"


def select_toolchain(arch: str) -> Tuple[str, str, str]:
    if arch == "arm64":
        cc = shutil.which("clang") or shutil.which("gcc")
        dis = shutil.which("llvm-objdump") or shutil.which("objdump")
        nm = shutil.which("llvm-nm") or shutil.which("nm")
    else:
        cc = shutil.which("gcc") or shutil.which("clang")
        dis = shutil.which("objdump") or shutil.which("llvm-objdump")
        nm = shutil.which("nm") or shutil.which("llvm-nm")
    if not cc or not dis or not nm:
        raise RuntimeError(f"Missing toolchain components (cc={cc}, objdump={dis}, nm={nm})")
    return cc, dis, nm


def compile_flags_for_arch(arch: str) -> List[str]:
    if arch == "x86_64":
        return ["-O2", "-std=c11", "-mno-80387", "-mno-mmx", "-mno-sse", "-mno-sse2",
                "-mgeneral-regs-only", "-Wall", "-Werror", "-fno-builtin"]
    return ["-O2", "-std=c11", "-mgeneral-regs-only", "-Wall", "-Werror", "-fno-builtin"]


def audit_object_disassembly(obj_path: Path, arch: str, dis_tool: str) -> Tuple[int, List[str]]:
    proc = subprocess.run(
        [dis_tool, "-d", "-j", ".text", str(obj_path)],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if proc.returncode != 0:
        return -1, [f"disasm_error: {proc.stderr.strip()}"]
    regex = ARM64_FP_OPCODE_RE if arch == "arm64" else X86_FP_OPCODE_RE
    hits: List[str] = []
    for line in proc.stdout.splitlines():
        if ":" not in line or line.rstrip().endswith(":"):
            continue
        parts = line.split("\t")
        insn = parts[-1].strip() if len(parts) >= 2 else line.split(":", 1)[1].strip()
        if not insn:
            continue
        mnemonic = insn.split()[0]
        if regex.fullmatch(mnemonic):
            hits.append(line.strip())
    return len(hits), hits


def audit_undefined_symbols(obj_path: Path, nm_tool: str) -> Tuple[List[str], List[str]]:
    proc = subprocess.run(
        [nm_tool, "-u", "--just-symbol-name", str(obj_path)],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if proc.returncode != 0:
        proc = subprocess.run([nm_tool, "-u", str(obj_path)], capture_output=True, text=True, timeout=15, check=False)
        syms = [ln.strip().split()[-1] for ln in proc.stdout.splitlines() if ln.strip()]
    else:
        syms = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    softfloat_hits, disallowed_ext = [], []
    for s in syms:
        clean_s = s.split("@")[0].lstrip(".")
        if SOFTFLOAT_PATTERNS.match(clean_s):
            softfloat_hits.append(clean_s)
        elif clean_s not in ALLOWED_UNDEFINED_SYMBOLS:
            disallowed_ext.append(clean_s)
    return softfloat_hits, disallowed_ext


def evaluate(
    program_path: str,
    arch: str = "auto",
    bench_iters: int = 50000,
    timeout_sec: int = 20,
    base_latency_ns: int = 5_000_000,
) -> Dict[str, object]:
    cand_path = Path(program_path).resolve()
    result: Dict[str, object] = {
        "combined_score": 0.0,
        "passed": False,
        "stage_reached": "INIT",
        "arch": detect_arch(arch),
        "candidate_path": str(cand_path),
        "candidate_sha512": "",
        "elf_sha256": "",
        "static_violations": [],
        "fpu_opcode_hits": -1,
        "softfloat_symbol_hits": -1,
        "disallowed_ext_symbols": [],
        "passed_checks": 0,
        "total_checks": 0,
        "invariant_score": 0.0,
        "efficiency_score": 0.0,
        "elapsed_ns": 0,
        "suite_status": {},
        "error": "",
    }
    if not cand_path.is_file():
        result["error"] = f"Candidate file not found: {cand_path}"
        return result

    raw_bytes = cand_path.read_bytes()
    result["candidate_sha512"] = hashlib.sha512(raw_bytes).hexdigest()
    source_text = raw_bytes.decode("utf-8", errors="replace")

    violations = static_source_audit(source_text)
    result["static_violations"] = violations
    if violations:
        result["stage_reached"] = "FAILED_STAGE0_STATIC"
        result["error"] = f"Static containment violations: {', '.join(violations)}"
        return result

    target_arch = str(result["arch"])
    try:
        cc, dis_tool, nm_tool = select_toolchain(target_arch)
    except RuntimeError as exc:
        result["stage_reached"] = "FAILED_TOOLCHAIN"
        result["error"] = str(exc)
        return result

    cflags = compile_flags_for_arch(target_arch)
    with tempfile.TemporaryDirectory(prefix="concordia_ae_") as tmp:
        tdir = Path(tmp)
        (tdir / "concordia_core.h").write_text(IMMUTABLE_HEADER_H, encoding="utf-8")
        (tdir / "alphaevolve_driver.c").write_text(IMMUTABLE_DRIVER_C, encoding="utf-8")
        cand_copy = tdir / "candidate.c"
        cand_copy.write_bytes(raw_bytes)
        cand_obj = tdir / "candidate.o"
        drv_obj = tdir / "driver.o"
        runner_elf = tdir / "eval_runner.elf"

        comp_cand = subprocess.run(
            [cc, *cflags, "-I", str(tdir), "-c", str(cand_copy), "-o", str(cand_obj)],
            capture_output=True, text=True, timeout=timeout_sec, check=False,
        )
        if comp_cand.returncode != 0:
            result["stage_reached"] = "FAILED_STAGE1_COMPILE"
            result["error"] = (comp_cand.stderr or comp_cand.stdout).strip()[:800]
            return result

        fpu_hits, fpu_lines = audit_object_disassembly(cand_obj, target_arch, dis_tool)
        result["fpu_opcode_hits"] = fpu_hits
        if fpu_hits != 0:
            result["stage_reached"] = "FAILED_STAGE2_FPU_OPCODE"
            result["error"] = f"Detected {fpu_hits} hardware FP opcode(s): {fpu_lines[:5]}"
            return result

        sf_hits, ext_hits = audit_undefined_symbols(cand_obj, nm_tool)
        result["softfloat_symbol_hits"] = len(sf_hits)
        result["disallowed_ext_symbols"] = ext_hits
        if sf_hits or ext_hits:
            result["stage_reached"] = "FAILED_STAGE2_SYMBOL_SMUGGLING"
            result["error"] = f"Disallowed external symbols -> softfloat={sf_hits}, ext={ext_hits}"
            return result

        comp_drv = subprocess.run(
            [cc, *cflags, "-I", str(tdir), "-c", str(tdir / "alphaevolve_driver.c"), "-o", str(drv_obj)],
            capture_output=True, text=True, timeout=timeout_sec, check=False,
        )
        if comp_drv.returncode != 0:
            result["stage_reached"] = "FAILED_DRIVER_COMPILE"
            result["error"] = comp_drv.stderr.strip()[:500]
            return result

        link_proc = subprocess.run(
            [cc, str(cand_obj), str(drv_obj), "-o", str(runner_elf)],
            capture_output=True, text=True, timeout=timeout_sec, check=False,
        )
        if link_proc.returncode != 0:
            result["stage_reached"] = "FAILED_STAGE1_LINK"
            result["error"] = link_proc.stderr.strip()[:500]
            return result

        result["elf_sha256"] = hashlib.sha256(runner_elf.read_bytes()).hexdigest()

        nonce_hex = f"{secrets.randbits(64):016x}"
        try:
            run_proc = subprocess.run(
                [str(runner_elf), nonce_hex, str(bench_iters)],
                capture_output=True, text=True, timeout=timeout_sec, check=False,
                env={"PATH": ""},
            )
        except subprocess.TimeoutExpired:
            result["stage_reached"] = "FAILED_STAGE3_TIMEOUT"
            result["error"] = f"Execution exceeded {timeout_sec}s timeout"
            return result

        eval_payload = None
        for line in run_proc.stdout.splitlines():
            if line.startswith("EVAL_JSON "):
                eval_payload = json.loads(line[len("EVAL_JSON "):])
                break

        if eval_payload is None:
            result["stage_reached"] = "FAILED_STAGE3_CRASH"
            result["error"] = f"Runner exited {run_proc.returncode} without EVAL_JSON: {run_proc.stderr.strip()[:300]}"
            return result

        passed_c = int(eval_payload["passed_checks"])
        total_c = int(eval_payload["total_checks"])
        elapsed_ns = int(eval_payload["elapsed_ns"])
        result["passed_checks"] = passed_c
        result["total_checks"] = total_c
        result["elapsed_ns"] = elapsed_ns
        result["suite_status"] = {
            "s1_m61": int(eval_payload["s1_m61"]),
            "s2_belnap": int(eval_payload["s2_belnap"]),
            "s3_secded": int(eval_payload["s3_secded"]),
            "s4_cubesphere": int(eval_payload["s4_cubesphere"]),
            "s5_lattice": int(eval_payload["s5_lattice"]),
        }

        inv_scaled_1e6 = (passed_c * 1_000_000) // total_c if total_c > 0 else 0
        result["invariant_score"] = inv_scaled_1e6 / 1_000_000.0

        if passed_c == total_c and total_c > 0:
            eff_scaled_1e6 = (base_latency_ns * 1_000_000) // (base_latency_ns + max(elapsed_ns, 1))
            comb_scaled_1e6 = 800_000 + (200_000 * eff_scaled_1e6) // 1_000_000
            result["efficiency_score"] = eff_scaled_1e6 / 1_000_000.0
            result["combined_score"] = comb_scaled_1e6 / 1_000_000.0
            result["passed"] = True
            result["stage_reached"] = "PASS_ALL_GATES"
        else:
            comb_scaled_1e6 = (500_000 * inv_scaled_1e6) // 1_000_000
            result["combined_score"] = comb_scaled_1e6 / 1_000_000.0
            result["passed"] = False
            result["stage_reached"] = "FAILED_STAGE3_INVARIANTS"
            result["error"] = f"Invariant mismatch: {passed_c}/{total_c} checks passed"

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Strict AlphaEvolve Zero-Float C11 Kernel Evaluator")
    parser.add_argument("candidate", help="Path to candidate C11 kernel source file")
    parser.add_argument("--arch", default="auto", choices=["auto", "x86_64", "arm64"])
    parser.add_argument("--bench-iters", type=int, default=50000)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    res = evaluate(args.candidate, arch=args.arch, bench_iters=args.bench_iters, timeout_sec=args.timeout)
    if args.json:
        print(json.dumps(res, indent=2, sort_keys=True))
    else:
        status = "PASS" if res["passed"] else "FAIL"
        print(
            f"[{status}] stage={res['stage_reached']} | score={res['combined_score']:.6f} "
            f"| checks={res['passed_checks']}/{res['total_checks']} | fpu_ops={res['fpu_opcode_hits']} "
            f"| softfloat={res['softfloat_symbol_hits']} | latency_ns={res['elapsed_ns']:,}"
        )
        if res["error"]:
            print(f"       reason: {res['error']}")
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
