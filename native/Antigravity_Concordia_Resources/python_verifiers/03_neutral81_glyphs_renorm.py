# Reference Verifier 03: 81-Strata Neutral Line, Floor/Imaginary Glyphs & b^2 Iconography Renormalization
from fractions import Fraction

def idx81(p4):
    t = [1 if x > 0 else (-1 if x < 0 else 0) for x in p4]
    return 27*(t[0]+1) + 9*(t[1]+1) + 3*(t[2]+1) + (t[3]+1)

assert idx81((-1,-1,-1,-1)) == 0 and idx81((0,0,0,0)) == 40 and idx81((1,1,1,1)) == 80
assert (int("101", 2) ^ int("010", 2)) == 7
for b in (2, 3, 4):
    p_atom = (Fraction(1, 10) / Fraction(1, b)) / 3
    p_infx = ((Fraction(1, 10) / 1) / b) / 3
    assert (p_atom / p_infx) == b * b
print("PASS 03_neutral81_glyphs_renorm | 81-strata=EXACT | M3 floor dual=EXACT | b^2 law=EXACT")
