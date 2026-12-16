pub const CS133_HZ: u64 = 9_192_631_770;
pub const ALPHA_INV_CODATA_1E9: u64 = 137_035_999_177;
pub const FIB_MERSENNE: [i64; 4] = [3, 7, 31, 8191];
pub const M61: u64 = (1u64 << 61) - 1;

#[repr(C, align(64))]
#[derive(Clone, Copy, Debug)]
pub struct AtomicConcordiaReg64 {
    pub cs133_ticks: u64,
    pub vibronic_4e_ticks: u64,
    pub m61_atomic_hash: u64,
    pub mass_micro_u: u64,
    pub semf_binding_kev: i32,
    pub atomic_z: u16,
    pub neutron_n: u16,
    pub reconvene_xyz: [i64; 3],
}
const _: () = assert!(core::mem::size_of::<AtomicConcordiaReg64>() == 64);

/// Exact integer arithmetic in Z[phi], phi^2 = phi + 1. Element = a + b*phi.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GoldenInt { pub a: i128, pub b: i128 }

impl GoldenInt {
    pub const ONE: Self = Self { a: 1, b: 0 };
    pub const PHI: Self = Self { a: 0, b: 1 };
    pub const INV_PHI: Self = Self { a: -1, b: 1 };

    pub fn checked_add(self, o: Self) -> Option<Self> {
        Some(Self { a: self.a.checked_add(o.a)?, b: self.b.checked_add(o.b)? })
    }
    pub fn checked_mul(self, o: Self) -> Option<Self> {
        let bb = self.b.checked_mul(o.b)?;
        Some(Self {
            a: self.a.checked_mul(o.a)?.checked_add(bb)?,
            b: self.a.checked_mul(o.b)?.checked_add(self.b.checked_mul(o.a)?)?.checked_add(bb)?,
        })
    }
    /// Norm a^2 + ab - b^2 (+-1 for units); `None` on overflow.
    pub fn checked_norm(self) -> Option<i128> {
        self.a.checked_mul(self.a)?.checked_add(self.a.checked_mul(self.b)?)?.checked_sub(self.b.checked_mul(self.b)?)
    }
    pub fn checked_pow_signed(n: i32) -> Option<Self> {
        let mut base = if n >= 0 { Self::PHI } else { Self::INV_PHI };
        let mut exp = n.unsigned_abs();
        let mut acc = Self::ONE;
        while exp > 0 {
            if (exp & 1) == 1 { acc = acc.checked_mul(base)?; }
            exp >>= 1;
            if exp > 0 { base = base.checked_mul(base)?; }
        }
        Some(acc)
    }
    pub fn add(self, o: Self) -> Self { self.checked_add(o).expect("GoldenInt add overflow") }
    pub fn mul(self, o: Self) -> Self { self.checked_mul(o).expect("GoldenInt mul overflow") }
    pub fn norm(self) -> i128 { self.checked_norm().expect("GoldenInt norm overflow") }
    pub fn pow_signed(n: i32) -> Self { Self::checked_pow_signed(n).expect("GoldenInt pow overflow") }
}

pub fn gcd_u64(mut a: u64, mut b: u64) -> u64 {
    while b != 0 { let t = a % b; a = b; b = t; }
    a
}

/// Cs-133 phase-locked loop: exact Bresenham accumulator for CPU cycles -> Cs ticks.
#[derive(Clone, Copy, Debug)]
pub struct AtomicClockPLL { pub p_clk: u64, pub q_cs: u64, pub phase_acc: u128, pub cs_ticks: u64 }

impl AtomicClockPLL {
    pub fn new(cpu_hz: u64) -> Self {
        if cpu_hz == 0 { return Self { p_clk: 0, q_cs: 0, phase_acc: 0, cs_ticks: 0 }; }
        let g = gcd_u64(cpu_hz, CS133_HZ);
        Self { p_clk: cpu_hz / g, q_cs: CS133_HZ / g, phase_acc: 0, cs_ticks: 0 }
    }
    /// Returns Cs ticks elapsed. A zero-frequency PLL is fail-closed (always 0 ticks).
    pub fn advance_cycles(&mut self, delta_cycles: u64) -> u64 {
        if self.p_clk == 0 { return 0; }
        let num = self.phase_acc + (delta_cycles as u128) * (self.q_cs as u128);
        let p = self.p_clk as u128;
        let ticks = (num / p) as u64;
        self.phase_acc = num % p;
        self.cs_ticks = self.cs_ticks.wrapping_add(ticks);
        ticks
    }
}


pub fn isqrt_u128(n: u128) -> u128 {
    if n < 2 { return n; }
    let mut x = 1u128 << ((128 - n.leading_zeros() + 1) / 2);
    loop { let nxt = (x + n / x) >> 1; if nxt >= x { break; } x = nxt; }
    x
}

pub fn icbrt_u128(n: u128) -> u128 {
    if n < 2 { return n; }
    let mut x = 1u128 << ((128 - n.leading_zeros() + 2) / 3);
    loop { let nxt = (2 * x + n / (x * x)) / 3; if nxt >= x { break; } x = nxt; }
    while (x + 1).saturating_pow(3) <= n { x += 1; }
    while x.saturating_pow(3) > n { x -= 1; }
    x
}

pub fn semf_binding_kev_int(z: u16, n: u16) -> i32 {
    let a = (z as u128) + (n as u128);
    if a <= 1 { return 0; }
    let s6: u128 = 1_000_000;
    let a13 = icbrt_u128(a * 1_000_000_000_000_000_000u128);
    let a23 = icbrt_u128((a * a) * 1_000_000_000_000_000_000u128);
    let a12 = isqrt_u128(a * 1_000_000_000_000u128);
    let vol: i128 = 15_750 * (a as i128);
    let surf: i128 = (17_800 * (a23 as i128)) / (s6 as i128);
    let (zi, ni) = (z as i128, n as i128);
    let coul: i128 = (711 * zi * (zi - 1) * (s6 as i128)) / (a13 as i128);
    let asym: i128 = (23_700 * (ni - zi) * (ni - zi)) / (a as i128);
    let pmag: i128 = (11_180 * (s6 as i128)) / (a12 as i128);
    let pair = match (z & 1, n & 1) { (0, 0) => pmag, (1, 1) => -pmag, _ => 0 };
    (vol - surf - coul - asym + pair) as i32
}

#[no_mangle]
pub extern "C" fn concordia_atomic_reconvene(
    cpu_hz: u64, cpu_cycles: u64, z: u16, n: u16, mass_micro_u: u64,
    vib_v: u16, rot_j: u16, omega_e: u64, omega_xe: u64, rot_b: u64,
    fib_tier: u8, out_reg: *mut AtomicConcordiaReg64,
) -> u8 {
    if out_reg.is_null() { return 0; }
    if cpu_hz == 0 { return 0; }
    let mut pll = AtomicClockPLL::new(cpu_hz);
    let cs_ticks = pll.advance_cycles(cpu_cycles);
    let tv1 = 2u64 * (vib_v as u64) + 1;
    let vib4 = 4u64.saturating_mul((z as u64) * (z as u64) * 137)
        .saturating_add(2u64.saturating_mul(omega_e).saturating_mul(tv1))
        .saturating_sub(omega_xe.saturating_mul(tv1 * tv1))
        .saturating_add(4u64.saturating_mul(rot_b).saturating_mul((rot_j as u64) * ((rot_j as u64) + 1)));
    let b_kev = semf_binding_kev_int(z, n);
    let ms = FIB_MERSENNE[(fib_tier as usize) % 4];
    let h = (z as u64 ^ (n as u64).rotate_left(13) ^ mass_micro_u ^ cs_ticks ^ ALPHA_INV_CODATA_1E9) % M61;
    let parent = [z as i64, n as i64, b_kev as i64];
    let exp = [
        parent[0] * ms + (h as i64).rem_euclid(ms),
        parent[1] * ms + ((h >> 16) as i64).rem_euclid(ms),
        parent[2] * ms + ((h >> 32) as i64).rem_euclid(ms),
    ];
    let ok = exp[0].div_euclid(ms) == parent[0] && exp[1].div_euclid(ms) == parent[1] && exp[2].div_euclid(ms) == parent[2];
    unsafe {
        *out_reg = AtomicConcordiaReg64 {
            cs133_ticks: cs_ticks, vibronic_4e_ticks: vib4, m61_atomic_hash: h,
            mass_micro_u, semf_binding_kev: b_kev, atomic_z: z, neutron_n: n, reconvene_xyz: exp,
        };
    }
    if ok { 2 } else { 0 }
}
