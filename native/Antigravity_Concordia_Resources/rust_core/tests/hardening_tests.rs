use concordia_rs::{concordia_process_batch_mt, concordia_reset_pool, ConcordiaReg64};

#[test]
fn multithreaded_batch_populates_all_64_registers_deterministically() {
    concordia_reset_pool();
    let count = 64usize;
    let mut regs = vec![
        ConcordiaReg64 {
            slot_id: 0,
            va48: 0,
            m61_hash: 0,
            parity_cw72_lo: 0,
            parity_cw72_hi: 0,
            belnap_state: 0,
            simplex_vertex: 0,
            cubesphere_face: 0,
            mersenne_tier: 0,
            e_lead: 0,
            e_trail: 0,
            tau_verdict: 0,
            lattice_xyz: [0; 3],
        };
        count
    ];

    let ok = concordia_process_batch_mt(
        regs.as_mut_ptr(),
        count,
        0xCAFE_BABE_1337_0001,
        0x0000_002A,
        3,
        4,
    );
    assert_eq!(ok, count);

    let mut seen_slots = std::collections::BTreeSet::new();
    for reg in &regs {
        assert_eq!(reg.tau_verdict, 2);
        assert_eq!(reg.e_lead ^ reg.e_trail, 1);
        assert!(reg.cubesphere_face < 6);
        assert_eq!(reg.mersenne_tier, 3);
        assert!(seen_slots.insert(reg.slot_id));
    }
    assert_eq!(seen_slots.len(), count);
}
