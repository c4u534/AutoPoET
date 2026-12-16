# AGENT.md - Concordia Zero-Float Reversible Geometric Memory Kernel

## 1. Mission & Architectural Identity
This workspace (`Antigravity_Concordia_Resources`) is the canonical resource root for the **Concordia Zero-Float Architecture**: a deterministic, bit-reversible, provenance-first memory, verification, and physical-anchorage kernel bridging discrete algebra, quantum/classical parity, atomic timing, and polyglot systems execution without IEEE-754 floating-point drift in the native core.

Every core module enforces one structural contract:
> **Information (I_ok) x Intelligence (Int_ok) x Being (B_ok) = 1** (`Delta_Concordia = 0`), enforced via idempotent observational closure `(O o P)(Psi_t) = Psi_t` and balanced-ternary remittance `tau in {-1, 0, +1}`.

## 2. File & Folder Inventory Map
- `SKILL.md`: Reusable skill specification and zero-float containment contract.
- `SESSION_MANIFEST.json`: SHA-512 cryptographic manifest sealing every file in this workspace.
- `Antigravity_Concordia_Resources_bundle.zip`: Ready-to-extract archive containing the full tree (`c_core/`, `rust_core/`, `cython_ext/`, `java_kernel/`, `docker/`, `scripts/`, `python_verifiers/`, `workbench/`, `.agents/rules/`).
- `docs/SESSION_DATA_FLOW_MAP.md`: Complete end-to-end derivation tracing how each mathematical obstruction resolved into an exact discrete layer.
- `c_core/`: Zero-float C11 hardware-level ALU (`M61` division-free hashing, Belnap 4-valued bilattice, Hsiao `(72,64)` SECDED, cubesphere faces, Fibonacci-Mersenne expand/contract) plus standalone zero-FPU verification executable (`verify_main.c`).
- `rust_core/`: Cargo crate (`cdylib` + `staticlib` + `wasm32-unknown-unknown`) statically linking `c_core`, implementing exact `Z[1/2, zeta_8]` Clifford+T qubits, 3-simplex negativity, atomic `mmap` address-pool concurrency (`src/lib.rs`), and SI Cs-133 Bresenham PLL + `Z[phi]` + integer SEMF nuclear lock (`src/atomic_lock.rs`).
- `scripts/`:
  - `alphaevolve_zero_float_evaluator.py`: Strict 4-stage AlphaEvolve / Google Labs Workbench automated evaluator (`-mgeneral-regs-only`, `objdump` / `llvm-objdump` `.text` scan, `nm -u` soft-float allowlist, nonce-seeded 7,861-check C11 invariant driver).
  - `env-setup.sh`: Antigravity Remote Agents cloud container bootstrap script.
  - `verify_no_fpu_x86.sh` & `verify_no_fpu_arm64.sh`: Standalone disassembly gates for `x86_64` and `ARM64`.
- `cython_ext/`, `java_kernel/`, `docker/`, `python_verifiers/`, `workbench/`, `.agents/rules/` (bundled inside `Antigravity_Concordia_Resources_bundle.zip`).

## 3. Data-Flow Pipeline (Assemblies A01-A12)
1. **Ingress & Iconographic Renormalization (`A01`, `A05`, `A06`):** Split inputs via `R_norm(s) = (F*, G)` into an idempotent canonical core on the 5-smooth lattice `D = 2^7 * 3^4 * 5^7 = 810,000,000` and a lossless gauge counterterm preserving `.` / `:` / `/` / `1\` / `1/2` vs `½` and 3x3 glyph geometry.
2. **Hashing & Manifold Projection (`A02`, `A03`, `A04`):** Full-spectrum SHA (`16`..`512` bits) + `M61` polynomial hashing feed the bijective mixed-radix `(3,6,9)` stack, exact `Sp(4, Z)` / `SO(4, Q)` / Cayley `U(2, Q)` rotors, and the 81-stratum balanced-ternary router (`16` open orthants + `65` neutral-line strata).
3. **Quantum, Atomic & Purity Anchorage (`A08`, `A09`):** Exact `Z[1/2, zeta_8]` Clifford+T circuits map 3-simplex negativity to Belnap `Both (11)`; hardware cycles lock to SI `Delta_nu_Cs = 9,192,631,770 Hz` via integer Bresenham PLL; integer SEMF + Ni (`Z=28`) / Co (`Z=27`) purity gates reject impurities fail-closed.
4. **Parity, Relativistic Error Gate & Entropy Conservation (`A07`, `A10`, `A11`, `A12`):**
   - Coupled Hsiao `(72,64)` SECDED + 2D spatial parity + 4-level VMM + `D4 x Z2` frame search + Minkowski interval `I_rel` + doubled-MAD route events to **KEEP**, **FILL** (1-bit heal), **FIT** (exact inverse frame or intact `M_disparate` outlier), or **NOT** (quarantine/fail-closed).
   - Null-to-neutral congruence is strictly gated on `W_in = W_det * W_sink` and Fredholm consistency `u^T b = 0`.
   - Three-body Jacobi medianship preserves observer-offset angular momentum (`M*L_obs = M*L_int + M*L_offset`) under bit-reversible KDK evolution and 4-round balanced Feistel hashing.
   - Athermal pretensile capacitance plasticity logs exact `(q, r)` slips for zero-error traceback; Hilbert `N^3` inverse Walsh-Hadamard (`U64^-1`) exposes diffuse global spectral disparities as concentrated reverse-entropy spikes.
5. **Persistent Register & Air-Gapped Execution:** Verified 64B/512B frames commit via zero-copy `mmap` (`E_lead ^ E_trail == 1` + SHA-256 seal) and replicate to SQLite3 WAL JSON tables with a chained SHA-512 ledger.

## 4. Operating Instructions for Antigravity Agents
- **Respect the Proposer-Evaluator Air Gap:** Conversational agents and evolutionary proposers edit source files; verification executes inside standalone compiled ELF binaries outside Python/IPython.
- **Run the Compile + Opcode Audit Gate on Every C/Rust Change:**
  - Antigravity Cloud (`x86_64`):
    ```bash
    gcc -O2 -std=c11 -mno-80387 -mno-mmx -mno-sse -mno-sse2 -mgeneral-regs-only -Wall -Werror -fno-builtin c_core/concordia_core.c c_core/verify_main.c -o concordia_zero_float.elf
    bash scripts/verify_no_fpu_x86.sh ./concordia_zero_float.elf
    ./concordia_zero_float.elf
    python3 scripts/alphaevolve_zero_float_evaluator.py c_core/concordia_core.c --arch x86_64 --json
    ```
  - Termux on Samsung Galaxy A16 (`ARM64`):
    ```bash
    clang -O2 -std=c11 -mgeneral-regs-only -Wall -Werror -fno-builtin c_core/concordia_core.c c_core/verify_main.c -o concordia_arm64.elf
    bash scripts/verify_no_fpu_arm64.sh ./concordia_arm64.elf
    ./concordia_arm64.elf
    python3 scripts/alphaevolve_zero_float_evaluator.py c_core/concordia_core.c --arch arm64 --json
    ```
- **Android / Termux Constraints:** Keep builds and `mmap` files inside Termux `$HOME` (never `/sdcard`), cap Cargo parallelism with `CARGO_BUILD_JOBS=2`, and avoid Docker dependencies on-device.
- **Prevent Integer Bit-Width Swell:** Flush nested `M13` strata and algebraic denominators into the sealed SQLite/Drive checkpoint sink before exceeding `i64`/`i128` safety bounds.
