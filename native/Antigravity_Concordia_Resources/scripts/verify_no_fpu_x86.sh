#!/usr/bin/env bash
set -euo pipefail
BIN="${1:?Usage: ./verify_no_fpu_x86.sh <binary.elf>}"
FP_HITS=$(objdump -d --disassemble=c_m61_mul --disassemble=c_m61_poly_hash \
  --disassemble=c_secded_parity --disassemble=c_secded_decode \
  --disassemble=c_cubesphere_face --disassemble=c_lattice_expand \
  --disassemble=c_lattice_contract "$BIN" \
  | grep -E '\b(fadd|fsub|fmul|fdiv|fld|fst|addss|subss|mulss|divss|addsd|subsd|mulsd|divsd|cvtsi2|cvtsd2|cvtss2|ucomis|comis|vadd|vmul|vdiv)\b' || true)
if [ -n "$FP_HITS" ]; then echo "FAIL: x86 FP instructions found:"; echo "$FP_HITS"; exit 1; fi
echo "PASS: 0 x86 floating-point instructions found in Concordia kernel symbols."
