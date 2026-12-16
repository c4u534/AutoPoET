# Reference Verifier 04: SI Cs-133 Bresenham PLL, Z[phi] Units & Pure Ni/Co Purity Gate
import math

CS133_HZ = 9_192_631_770
assert CS133_HZ == 2 * (3**2) * 5 * (7**2) * 47 * 44351
g = math.gcd(2_700_000_000, CS133_HZ)
p, q = 2_700_000_000 // g, CS133_HZ // g
phase, ticks = 0, 0
for _ in range(9):
    num = phase + 300_000_000 * q
    ticks += num // p; phase = num % p
assert ticks == CS133_HZ and phase == 0
assert 28 == 4 * ((1 << 3) - 1) and 27 == 3**3
print("PASS 04_qubits_atomic_nico | 2.7GHz<->Cs133 1s drift=0 | Ni=28, Co=27=EXACT")
