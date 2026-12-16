use concordia_rs::{quad2_sign_checked, Quad8};

#[test]
fn quad8_checked_matches_unchecked_on_small_values() {
    let a = Quad8::norm([3, -2, 5, 7], 0);
    let b = Quad8::norm([1, 4, -6, 2], 0);
    assert_eq!(a.checked_mul(b), Some(a.mul(b)));
    assert_eq!(a.checked_add(b), Some(a.add(b)));
    assert_eq!(a.checked_sub(b), Some(a.sub(b)));
}

#[test]
fn quad8_checked_mul_detects_overflow() {
    let big = Quad8 { c: [i128::MAX, 0, 0, 0], k: 0 };
    assert_eq!(big.checked_mul(big), None);
    let big2 = Quad8 { c: [1i128 << 100, 1i128 << 100, 0, 0], k: 0 };
    assert_eq!(big2.checked_mul(big2), None);
}

#[test]
fn quad8_checked_add_sub_detect_overflow_and_shift() {
    let big = Quad8 { c: [i128::MAX, 0, 0, 0], k: 0 };
    assert_eq!(big.checked_add(big), None);
    let neg = Quad8 { c: [i128::MIN, 0, 0, 0], k: 0 };
    assert_eq!(neg.checked_sub(big), None);
    // alignment shift overflow: k differs by 127 on a large coefficient
    let hi = Quad8 { c: [1i128 << 100, 0, 0, 0], k: 0 };
    let lo = Quad8 { c: [1, 0, 0, 0], k: 60 };
    assert_eq!(hi.checked_add(lo), None);
}

#[test]
fn quad2_sign_checked_exact_small() {
    assert_eq!(quad2_sign_checked(0, 0), Some(0));
    assert_eq!(quad2_sign_checked(3, 2), Some(1));
    assert_eq!(quad2_sign_checked(-3, -2), Some(-1));
    // 3 - 2*sqrt2 = 0.17 > 0 ; 2 - 2*sqrt2 < 0
    assert_eq!(quad2_sign_checked(3, -2), Some(1));
    assert_eq!(quad2_sign_checked(2, -2), Some(-1));
    assert_eq!(quad2_sign_checked(-3, 2), Some(-1));
    assert_eq!(quad2_sign_checked(-2, 2), Some(1));
}

#[test]
fn quad2_sign_checked_overflow_is_none_not_wrong() {
    // a^2 = 2^2*(2^70)^2 overflows u128 -> must not silently wrap
    assert_eq!(quad2_sign_checked(1i128 << 70, -(1i128 << 69)), None);
    assert_eq!(quad2_sign_checked(i128::MIN, 1), None);
    assert_eq!(quad2_sign_checked(i128::MAX, -i128::MAX), None);
}
