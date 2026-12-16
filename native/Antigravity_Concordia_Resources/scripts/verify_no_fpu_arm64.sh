#!/usr/bin/env bash
set -euo pipefail
BIN="${1:?Usage: ./verify_no_fpu_arm64.sh <binary.elf>}"
FP_HITS=$(llvm-objdump -d --disassemble-symbols=c_m61_mul,c_m61_poly_hash,c_secded_parity,c_secded_decode,c_cubesphere_face,c_lattice_expand,c_lattice_contract "$BIN" \
  | grep -E '\b(fadd|fsub|fmul|fdiv|fmadd|fmsub|fnmadd|fnmsub|fsqrt|fcmp|fcmpe|fcvt[a-z]*|scvtf|ucvtf|fmov|fabs|fneg|frint[a-z]*|fmax|fmin)\b' || true)
if [ -n "$FP_HITS" ]; then echo "FAIL: ARM64 FP instructions found:"; echo "$FP_HITS"; exit 1; fi
echo "PASS: 0 ARM64 floating-point instructions found in Concordia kernel symbols."
