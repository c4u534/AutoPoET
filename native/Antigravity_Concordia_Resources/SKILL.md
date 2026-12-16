---
name: concordia-drive-resource-assembler
description: Provisions the Antigravity_Concordia_Resources Google Drive workspace, materializes all 12 zero-float Concordia assemblies, generates AGENT.md and SHA-512 manifests, and enforces compiler-level zero-float binary verification across x86_64 Antigravity Cloud and ARM64 Termux environments.
version: 1.1.0
containment_policy: proposer-evaluator-air-gap
targets:
  - google-drive-resource-folder
  - antigravity-remote-agents-x86_64
  - termux-android-arm64
  - google-labs-alpha-evolve-evaluator
---

# Skill: concordia-drive-resource-assembler

## Purpose
Instantiate and maintain a self-contained, auditable Google Drive resource folder (`Antigravity_Concordia_Resources`) anchoring the 12-assembly Concordia Zero-Float Reversible Geometric Memory Kernel with verified C11/Rust native cores, AlphaEvolve fitness evaluation, and full SHA-512 provenance.

## Hard Containment Rules
1. **Zero Floating-Point Types in Native Core:** `c_core/*` and `rust_core/*` must exclude `float`, `double`, `f32`, `f64`, `libm`, and hardware FPU/SIMD floating-point instructions.
2. **Proposer-Evaluator Air Gap:** AI/LLM layers author or mutate candidates; verification runs inside standalone compiled ELF binaries outside Python/IPython.
3. **Compiler + Disassembly + Symbol Gate:** Native C11 builds compile with `-mgeneral-regs-only` (plus `-mno-80387 -mno-mmx -mno-sse -mno-sse2` on `x86_64`) and must pass `scripts/alphaevolve_zero_float_evaluator.py` with `fpu_opcode_hits == 0` and `softfloat_symbol_hits == 0`.
4. **No Silent Erasure:** Export exact gauge counterterms, plastic remainders, or kernel sinks before committing state transitions.
5. **Honest Metrological Boundaries:** Tag empirical constants (`CODATA 2022`, `AME2020`, host crystal oscillator drift) with explicit tracked integer residuals rather than conflating them with pure mathematical identities.

## Operational Workflow
1. Attach `Antigravity_Concordia_Resources` in Antigravity Web via **Remote Conversations -> New Project -> + Add Resource -> Google Drive**.
2. Copy `scripts/env-setup.sh` into **Project Settings -> Environment -> Setup script**.
3. If unpacking the complete polyglot tree (`cython_ext/`, `java_kernel/`, `docker/`, `python_verifiers/`, `workbench/`, `.agents/rules/`), extract `Antigravity_Concordia_Resources_bundle.zip`.
4. Run `python3 scripts/alphaevolve_zero_float_evaluator.py c_core/concordia_core.c --json` after every candidate mutation to confirm `PASS_ALL_GATES`.
