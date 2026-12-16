# Reference Verifier 01: 5-Smooth Lattice (D=810M), Mixed-Radix (3,6,9) & Cayley U(2, Q) Symplectic
import math
from fractions import Fraction
import numpy as np

D_SMOOTH = (2**7) * (3**4) * (5**7)
assert D_SMOOTH == 810_000_000 and D_SMOOTH % 81 == 0 and D_SMOOTH % 128 == 0

n_test = (1 << 200) + 137035999177
r3, q1 = n_test % 3, n_test // 3
r6, q2 = q1 % 6, q1 // 6
r9, q3 = q2 % 9, q2 // 9
assert r3 + 3 * r6 + 18 * r9 + 162 * q3 == n_test

def cayley(t: Fraction):
    m, n = t.numerator, t.denominator
    c, s, d = n*n - m*m, 2*m*n, n*n + m*m
    g = math.gcd(math.gcd(abs(c), abs(s)), d)
    return c//g, s//g, d//g

c1, s1, d1 = cayley(Fraction(1, 15))
c2, s2, d2 = cayley(Fraction(1, 20))
D = d1 * d2
J4 = np.array([[0,0,1,0],[0,0,0,1],[-1,0,0,0],[0,-1,0,0]], dtype=np.int64)
M = np.array([[c1*d2,0,-s1*d2,0],[0,c2*d1,0,-s2*d1],[s1*d2,0,c1*d2,0],[0,s2*d1,0,c2*d1]], dtype=np.int64)
assert np.array_equal(M.T @ J4 @ M, (D*D) * J4) and np.array_equal(M.T @ M, (D*D) * np.eye(4, dtype=np.int64))
print("PASS 01_lattice_369_symplectic | D=810,000,000 | (3,6,9)=EXACT | U(2,Q)=EXACT")
