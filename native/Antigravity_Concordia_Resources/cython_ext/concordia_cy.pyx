# cython: language_level=3, boundscheck=False, wraparound=False
from libc.stdint cimport uint8_t, uint32_t, uint64_t, int64_t
from libc.stddef cimport size_t

cdef extern from "../c_core/concordia_core.h" nogil:
    ctypedef struct ConcordiaReg64:
        uint64_t slot_id
        uint64_t va48
        uint64_t m61_hash
        uint64_t parity_cw72_lo
        uint8_t  parity_cw72_hi
        uint8_t  belnap_state
        uint8_t  simplex_vertex
        uint8_t  cubesphere_face
        uint8_t  mersenne_tier
        uint8_t  e_lead
        uint8_t  e_trail
        uint8_t  tau_verdict
        int64_t  lattice_xyz[3]

cdef extern from * nogil:
    """
    void concordia_reset_pool(void);
    uint8_t concordia_process_slot(uint64_t seed, uint32_t gate_mask, uint8_t ba, uint8_t bb, uint8_t tier, ConcordiaReg64 *out_reg);
    size_t concordia_process_batch_mt(ConcordiaReg64 *base_ptr, size_t count, uint64_t seed_base, uint32_t gate_mask, uint8_t tier, size_t num_threads);
    """
    void concordia_reset_pool()
    uint8_t concordia_process_slot(uint64_t seed, uint32_t gate_mask, uint8_t ba, uint8_t bb, uint8_t tier, ConcordiaReg64 *out_reg)
    size_t concordia_process_batch_mt(ConcordiaReg64 *base_ptr, size_t count, uint64_t seed_base, uint32_t gate_mask, uint8_t tier, size_t num_threads)

def reset_pool():
    with nogil:
        concordia_reset_pool()

def process_slot_mmap(unsigned char[:] mmap_buf, size_t index, uint64_t seed, uint32_t gate_mask, uint8_t ba, uint8_t bb, uint8_t tier):
    cdef ConcordiaReg64 *ptr = (<ConcordiaReg64 *>&mmap_buf[0]) + index
    cdef uint8_t tau
    with nogil:
        tau = concordia_process_slot(seed, gate_mask, ba, bb, tier, ptr)
    return tau

def process_mmap_buffer_mt(unsigned char[:] mmap_buf, size_t count, uint64_t seed_base, uint32_t gate_mask, uint8_t tier, size_t num_threads=4):
    if <size_t>mmap_buf.shape[0] < count * sizeof(ConcordiaReg64):
        raise ValueError("mmap buffer too small for requested 64-byte register count.")
    cdef ConcordiaReg64 *ptr = <ConcordiaReg64 *>&mmap_buf[0]
    cdef size_t ok_count
    with nogil:
        ok_count = concordia_process_batch_mt(ptr, count, seed_base, gate_mask, tier, num_threads)
    return ok_count
