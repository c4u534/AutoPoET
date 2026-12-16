use concordia_rs::atomic_lock::*;

#[test]
fn golden_phi_powers_are_fibonacci() {
    let mut f = (0i128, 1i128); // F0, F1
    for n in 1..=60i32 {
        let p = GoldenInt::pow_signed(n);
        // phi^n = F(n-1) + F(n) phi
        assert_eq!(p.b, f.1, "F({n})");
        assert_eq!(p.a, f.0, "F({}-1)", n);
        f = (f.1, f.0 + f.1);
    }
}

#[test]
fn golden_norm_is_plus_minus_one_for_units() {
    for n in -40..=40i32 {
        let p = GoldenInt::pow_signed(n);
        assert_eq!(p.norm().abs(), 1, "n={n}");
    }
}

#[test]
fn golden_pow_inverse_roundtrip() {
    for n in 0..=40i32 {
        let prod = GoldenInt::pow_signed(n).mul(GoldenInt::pow_signed(-n));
        assert_eq!(prod, GoldenInt::ONE, "n={n}");
    }
    assert_eq!(GoldenInt::PHI.mul(GoldenInt::PHI), GoldenInt { a: 1, b: 1 });
}

#[test]
fn golden_checked_detects_overflow() {
    assert!(GoldenInt::checked_pow_signed(60).is_some());
    assert!(GoldenInt::checked_pow_signed(300).is_none());
    assert!(GoldenInt::checked_pow_signed(-300).is_none());
    let big = GoldenInt { a: i128::MAX, b: 1 };
    assert!(big.checked_mul(big).is_none());
    assert!(big.checked_add(big).is_none());
    assert_eq!(GoldenInt::PHI.checked_mul(GoldenInt::PHI), Some(GoldenInt { a: 1, b: 1 }));
}

#[test]
fn pll_is_exact_for_2p7_ghz() {
    let mut pll = AtomicClockPLL::new(2_700_000_000);
    assert_eq!((pll.p_clk, pll.q_cs), (30_000_000, 102_140_353));
    assert_eq!(pll.advance_cycles(30_000_000), 102_140_353);
    assert_eq!(pll.phase_acc, 0);
    assert_eq!(pll.cs_ticks, 102_140_353);
}

#[test]
fn pll_chunked_advance_equals_single_advance() {
    let total: u64 = 1_234_567_891;
    let mut a = AtomicClockPLL::new(3_000_000_007);
    let one = a.advance_cycles(total);
    let mut b = AtomicClockPLL::new(3_000_000_007);
    let mut sum = 0u64;
    let mut left = total;
    let mut step = 1u64;
    while left > 0 { let d = step.min(left); sum += b.advance_cycles(d); left -= d; step = step * 3 + 1; }
    assert_eq!(one, sum);
    assert_eq!(a.phase_acc, b.phase_acc);
    assert!(b.phase_acc < b.p_clk as u128);
}

#[test]
fn pll_zero_hz_is_fail_closed() {
    let mut pll = AtomicClockPLL::new(0);
    assert_eq!(pll.advance_cycles(1000), 0);
}

#[test]
fn reconvene_matches_pll_and_rejects_zero_hz() {
    let mut reg = core::mem::MaybeUninit::<AtomicConcordiaReg64>::zeroed();
    let tau = concordia_atomic_reconvene(2_700_000_000, 30_000_000, 26, 30, 55_934_936, 1, 1, 10, 1, 1, 2, reg.as_mut_ptr());
    let r = unsafe { reg.assume_init() };
    assert_eq!(tau, 2);
    assert_eq!(r.cs133_ticks, 102_140_353);
    let mut reg2 = core::mem::MaybeUninit::<AtomicConcordiaReg64>::zeroed();
    assert_eq!(concordia_atomic_reconvene(0, 5, 1, 1, 1, 0, 0, 0, 0, 0, 0, reg2.as_mut_ptr()), 0);
}
