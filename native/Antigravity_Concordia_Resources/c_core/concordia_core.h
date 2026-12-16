#ifndef CONCORDIA_CORE_H
#define CONCORDIA_CORE_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct __attribute__((aligned(64))) {
    uint64_t slot_id;
    uint64_t va48;
    uint64_t m61_hash;
    uint64_t parity_cw72_lo;
    uint8_t  parity_cw72_hi;
    uint8_t  belnap_state;
    uint8_t  simplex_vertex;
    uint8_t  cubesphere_face;
    uint8_t  mersenne_tier;
    uint8_t  e_lead;
    uint8_t  e_trail;
    uint8_t  tau_verdict;
    int64_t  lattice_xyz[3];
} ConcordiaReg64;

_Static_assert(sizeof(ConcordiaReg64) == 64, "ConcordiaReg64 must be exactly 64 bytes");
_Static_assert(_Alignof(ConcordiaReg64) == 64, "ConcordiaReg64 must be 64-byte aligned");

uint64_t c_m61_mul(uint64_t a, uint64_t b);
uint64_t c_m61_poly_hash(const uint64_t *words, size_t len, uint64_t seed);
uint8_t  c_belnap_and(uint8_t a, uint8_t b);
uint8_t  c_belnap_or(uint8_t a, uint8_t b);
uint8_t  c_belnap_not(uint8_t a);
uint8_t  c_belnap_merge(uint8_t a, uint8_t b);
uint8_t  c_belnap_consensus(uint8_t a, uint8_t b);
uint8_t  c_secded_parity(uint64_t data64);
uint8_t  c_secded_decode(uint64_t cw_lo, uint8_t cw_hi, uint64_t *out_data64);
uint8_t  c_cubesphere_face(int64_t x, int64_t y, int64_t z);
void     c_lattice_expand(const int64_t in_xyz[3], uint8_t tier, const int64_t res_xyz[3], int64_t out_xyz[3]);
void     c_lattice_contract(const int64_t in_xyz[3], uint8_t tier, int64_t out_xyz[3], int64_t out_res[3]);

#ifdef __cplusplus
}
#endif
#endif
