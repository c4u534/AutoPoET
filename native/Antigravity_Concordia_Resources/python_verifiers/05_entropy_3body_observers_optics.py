# Reference Verifier 05: Pre-Congruence Entropy Gate & Hilbert N^3 U64 Reverse-Entropy Optics
import numpy as np

A_S = np.array([[2,1,0,3],[1,3,1,4],[0,2,1,2],[3,4,1,7]], dtype=np.int64)
U_L = np.array([1,1,0,-1], dtype=np.int64)
A_INV = np.array([[1,-1,1],[-1,2,-2],[2,-4,5]], dtype=np.int64)
x0 = np.array([42, 137, 28, 27], dtype=np.int64)
b0 = A_S @ x0
assert int(U_L @ b0) == 0
y = A_INV @ b0[:3]
assert [int(y[0])-27, int(y[1])-27, int(y[2]), 27] == x0.tolist()

H4 = np.array([[1,1,1,1],[1,-1,1,-1],[1,1,-1,-1],[1,-1,-1,1]], dtype=np.int64)
U64 = np.kron(np.kron(H4, H4), H4)
chk = np.array([2 if ((x+y+z)&1)==0 else -2 for x in range(4) for y in range(4) for z in range(4)], dtype=np.int64)
inv_chk = U64.T @ chk
assert int(np.count_nonzero(chk)) == 64 and int(np.count_nonzero(inv_chk)) == 1
assert int(np.dot(inv_chk, inv_chk)) == 64 * int(np.dot(chk, chk))
print("PASS 05_entropy_3body_observers_optics | Pre-Congruence=EXACT | U64 Reverse-Entropy Spike=64->1")
