#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <inttypes.h>
#include <limits.h>
#include "concordia_core.h"

static void req(int c, const char *m) {
    if (!c) {
        fprintf(stderr, "FAIL: %s\n", m);
        exit(1);
    }
}

int main(void) {
    const uint64_t M61 = (1ULL << 61) - 1ULL;
    uint64_t words[4] = {9192631770ULL, 137035999177ULL, 28ULL, 27ULL};
    uint64_t h1 = c_m61_poly_hash(words, 4, 9192631770ULL);
    req(h1 == c_m61_poly_hash(words, 4, 9192631770ULL) && h1 < M61, "M61 hash");
    req(c_belnap_merge(2, 1) == 3 && c_belnap_consensus(3, 2) == 2, "Belnap ALU");
    uint64_t ref64 = 0x814224183C0601FFULL, dec = 0;
    uint8_t p8 = c_secded_parity(ref64);
    req(c_secded_decode(ref64, p8, &dec) == 2 && dec == ref64, "SECDED 0-bit");
    req(c_secded_decode(ref64 ^ (1ULL << 29), p8, &dec) == 1 && dec == ref64, "SECDED 1-bit");
    req(c_secded_decode(ref64 ^ ((1ULL << 10) | (1ULL << 42)), p8, &dec) == 0, "SECDED 2-bit");
    req(c_cubesphere_face(INT64_MIN, INT64_MAX, 0) == 1, "Cubesphere INT64_MIN X");
    req(c_cubesphere_face(0, INT64_MIN, INT64_MAX) == 3, "Cubesphere INT64_MIN Y");
    req(c_cubesphere_face(INT64_MAX, 0, INT64_MIN) == 5, "Cubesphere INT64_MIN Z");
    int64_t p[3] = {28, 27, -137}, r[3] = {41, 13, 79}, ex[3], rx[3], rr[3];
    c_lattice_expand(p, 3, r, ex);
    c_lattice_contract(ex, 3, rx, rr);
    for (int i = 0; i < 3; i++) req(rx[i] == p[i] && rr[i] == r[i], "M13 reconvene");
    printf("PASS [ZERO-FLOAT C11 ELF] | Reg64=%zuB | M61=0x%016" PRIx64 " | SECDED=OK | M13=EXACT_0\n",
           sizeof(ConcordiaReg64), h1);
    return 0;
}
