# Zero-Float Containment Rule
- Core kernels in `c_core/` and `rust_core/` MUST use exact integer or algebraic ring arithmetic with zero `float`, `double`, `f32`, or `f64` types.
- Never substitute Python floating-point evaluation for native ELF verification.
- Every C11 build MUST compile with `-mgeneral-regs-only` (plus `-mno-80387 -mno-mmx -mno-sse -mno-sse2` on `x86_64`) and pass `scripts/alphaevolve_zero_float_evaluator.py` (`fpu_opcode_hits == 0`, `softfloat_symbol_hits == 0`, all 7,861 integer checks passing).
