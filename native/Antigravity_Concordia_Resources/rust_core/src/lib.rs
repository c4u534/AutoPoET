pub mod atomic_lock;
use core::sync::atomic::{AtomicU64, Ordering};

#[repr(C, align(64))]
#[derive(Clone, Copy, Debug)]
pub struct ConcordiaReg64 {
    pub slot_id: u64,
    pub va48: u64,
    pub m61_hash: u64,
    pub parity_cw72_lo: u64,
    pub parity_cw72_hi: u8,
    pub belnap_state: u8,
    pub simplex_vertex: u8,
    pub cubesphere_face: u8,
    pub mersenne_tier: u8,
    pub e_lead: u8,
    pub e_trail: u8,
    pub tau_verdict: u8,
    pub lattice_xyz: [i64; 3],
}
const _: () = assert!(core::mem::size_of::<ConcordiaReg64>() == 64);

#[cfg(not(target_arch = "wasm32"))]
extern "C" {
    fn c_m61_poly_hash(words: *const u64, len: usize, seed: u64) -> u64;
    fn c_belnap_merge(a: u8, b: u8) -> u8;
    fn c_secded_parity(data64: u64) -> u8;
    fn c_secded_decode(cw_lo: u64, cw_hi: u8, out_data64: *mut u64) -> u8;
    fn c_cubesphere_face(x: i64, y: i64, z: i64) -> u8;
    fn c_lattice_expand(in_xyz: *const i64, tier: u8, res_xyz: *const i64, out_xyz: *mut i64);
    fn c_lattice_contract(in_xyz: *const i64, tier: u8, out_xyz: *mut i64, out_res: *mut i64);
}

#[cfg(target_arch = "wasm32")]
mod wasm_c_equiv {
    const M61: u64 = (1u64 << 61) - 1;
    const LADDER: [i64; 7] = [7, 31, 127, 8191, 131071, 524287, 2147483647];
    const HSIAO_COLS: [u8; 64] = [
        0x07, 0x0B, 0x0D, 0x0E, 0x13, 0x15, 0x16, 0x19,
        0x1A, 0x1C, 0x23, 0x25, 0x26, 0x29, 0x2A, 0x2C,
        0x31, 0x32, 0x34, 0x38, 0x43, 0x45, 0x46, 0x49,
        0x4A, 0x4C, 0x51, 0x52, 0x54, 0x58, 0x61, 0x62,
        0x64, 0x68, 0x70, 0x83, 0x85, 0x86, 0x89, 0x8A,
        0x8C, 0x91, 0x92, 0x94, 0x98, 0xA1, 0xA2, 0xA4,
        0xA8, 0xB0, 0xC1, 0xC2, 0xC4, 0xC8, 0xD0, 0xE0,
        0x1F, 0x2F, 0x37, 0x3B, 0x3D, 0x3E, 0x4F, 0x57,
    ];

    fn m61_mul(a: u64, b: u64) -> u64 {
        let p = ((a % M61) as u128) * ((b % M61) as u128);
        let mut s = ((p & (M61 as u128)) as u64) + (((p >> 61) & (M61 as u128)) as u64) + ((p >> 122) as u64);
        s = (s & M61) + (s >> 61);
        if s >= M61 { s -= M61; }
        s
    }

    pub unsafe fn c_m61_poly_hash(words: *const u64, len: usize, seed: u64) -> u64 {
        let base = (seed % (M61 - 2)) + 2;
        let mut acc = 1u64;
        for i in 0..len {
            let w = *words.add(i);
            let mut wm = (w & M61) + (w >> 61);
            if wm >= M61 { wm -= M61; }
            acc = m61_mul(acc, base) + wm;
            if acc >= M61 { acc -= M61; }
        }
        acc
    }

    pub unsafe fn c_belnap_merge(a: u8, b: u8) -> u8 { (a | b) & 3 }

    pub unsafe fn c_secded_parity(data64: u64) -> u8 {
        let mut p = 0u8;
        let mut t = data64;
        while t != 0 {
            p ^= HSIAO_COLS[t.trailing_zeros() as usize];
            t &= t - 1;
        }
        p
    }

    pub unsafe fn c_secded_decode(cw_lo: u64, cw_hi: u8, out_data64: *mut u64) -> u8 {
        let syn = cw_hi ^ c_secded_parity(cw_lo);
        if syn == 0 { *out_data64 = cw_lo; return 2; }
        if (syn.count_ones() & 1) == 1 {
            for i in 0..64 {
                if HSIAO_COLS[i] == syn { *out_data64 = cw_lo ^ (1u64 << i); return 1; }
            }
            if syn.count_ones() == 1 { *out_data64 = cw_lo; return 1; }
        }
        *out_data64 = 0;
        0
    }

    pub unsafe fn c_cubesphere_face(x: i64, y: i64, z: i64) -> u8 {
        let (ax, ay, az) = (x.unsigned_abs(), y.unsigned_abs(), z.unsigned_abs());
        if ax >= ay && ax >= az { if x >= 0 { 0 } else { 1 } }
        else if ay >= ax && ay >= az { if y >= 0 { 2 } else { 3 } }
        else if z >= 0 { 4 } else { 5 }
    }

    pub unsafe fn c_lattice_expand(in_xyz: *const i64, tier: u8, res_xyz: *const i64, out_xyz: *mut i64) {
        let m = LADDER[(tier as usize) % 7];
        for i in 0..3 {
            let r = (*res_xyz.add(i)).rem_euclid(m);
            *out_xyz.add(i) = (*in_xyz.add(i)).wrapping_mul(m).wrapping_add(r);
        }
    }

    pub unsafe fn c_lattice_contract(in_xyz: *const i64, tier: u8, out_xyz: *mut i64, out_res: *mut i64) {
        let m = LADDER[(tier as usize) % 7];
        for i in 0..3 {
            let v = *in_xyz.add(i);
            let r = v.rem_euclid(m);
            *out_res.add(i) = r;
            *out_xyz.add(i) = v.div_euclid(m);
        }
    }
}

#[cfg(target_arch = "wasm32")]
use wasm_c_equiv::*;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Quad8 { pub c: [i128; 4], pub k: u32 }
impl Quad8 {
    pub const ZERO: Self = Self { c: [0,0,0,0], k: 0 };
    pub const ONE:  Self = Self { c: [1,0,0,0], k: 0 };
    pub const ZETA: Self = Self { c: [0,1,0,0], k: 0 };
    pub const IS2:  Self = Self { c: [0,1,0,-1], k: 1 };
    pub fn norm(mut c: [i128; 4], mut k: u32) -> Self {
        if c == [0,0,0,0] { return Self::ZERO; }
        while k > 0 && ((c[0]|c[1]|c[2]|c[3]) & 1) == 0 { for v in &mut c { *v >>= 1; } k -= 1; }
        Self { c, k }
    }
    /// Left-shift with overflow detection (`<<` alone silently drops high bits).
    fn shl_checked(v: i128, s: u32) -> Option<i128> {
        if s >= 127 { return if v == 0 { Some(0) } else { None }; }
        let r = v << s;
        if (r >> s) == v { Some(r) } else { None }
    }
    fn align(self, o: Self) -> Option<([i128; 4], [i128; 4], u32)> {
        let km = self.k.max(o.k);
        let (s1, s2) = (km - self.k, km - o.k);
        let mut x = [0i128; 4];
        let mut y = [0i128; 4];
        for i in 0..4 { x[i] = Self::shl_checked(self.c[i], s1)?; y[i] = Self::shl_checked(o.c[i], s2)?; }
        Some((x, y, km))
    }
    pub fn checked_add(self, o: Self) -> Option<Self> {
        let (x, y, km) = self.align(o)?;
        Some(Self::norm([x[0].checked_add(y[0])?, x[1].checked_add(y[1])?, x[2].checked_add(y[2])?, x[3].checked_add(y[3])?], km))
    }
    pub fn checked_sub(self, o: Self) -> Option<Self> {
        let (x, y, km) = self.align(o)?;
        Some(Self::norm([x[0].checked_sub(y[0])?, x[1].checked_sub(y[1])?, x[2].checked_sub(y[2])?, x[3].checked_sub(y[3])?], km))
    }
    pub fn checked_mul(self, o: Self) -> Option<Self> {
        let (a, b) = (self.c, o.c);
        let m = |x: i128, y: i128| x.checked_mul(y);
        let c0 = m(a[0], b[0])?.checked_sub(m(a[1], b[3])?)?.checked_sub(m(a[2], b[2])?)?.checked_sub(m(a[3], b[1])?)?;
        let c1 = m(a[0], b[1])?.checked_add(m(a[1], b[0])?)?.checked_sub(m(a[2], b[3])?)?.checked_sub(m(a[3], b[2])?)?;
        let c2 = m(a[0], b[2])?.checked_add(m(a[1], b[1])?)?.checked_add(m(a[2], b[0])?)?.checked_sub(m(a[3], b[3])?)?;
        let c3 = m(a[0], b[3])?.checked_add(m(a[1], b[2])?)?.checked_add(m(a[2], b[1])?)?.checked_add(m(a[3], b[0])?)?;
        Some(Self::norm([c0, c1, c2, c3], self.k.checked_add(o.k)?))
    }
    pub fn add(self, o: Self) -> Self { self.checked_add(o).expect("Quad8 add overflow") }
    pub fn sub(self, o: Self) -> Self { self.checked_sub(o).expect("Quad8 sub overflow") }
    pub fn mul(self, o: Self) -> Self { self.checked_mul(o).expect("Quad8 mul overflow") }
    pub fn conj(self) -> Self { Self { c: [self.c[0], -self.c[3], -self.c[2], -self.c[1]], k: self.k } }
}

/// Sign of a + b*sqrt(2). `None` if the exact comparison would overflow u128 (fail-closed).
pub fn quad2_sign_checked(a: i128, b: i128) -> Option<i8> {
    if a == 0 && b == 0 { return Some(0); }
    if a >= 0 && b >= 0 { return Some(1); }
    if a <= 0 && b <= 0 { return Some(-1); }
    let (ua, ub) = (a.unsigned_abs(), b.unsigned_abs());
    let a2 = ua.checked_mul(ua)?;
    let b2 = ub.checked_mul(ub)?.checked_mul(2)?;
    Some(if a > 0 { if a2 > b2 { 1 } else { -1 } } else if b2 > a2 { 1 } else { -1 })
}

/// Overflow-checked qubit evaluation. `None` means an intermediate exceeded i128 (fail-closed).
fn eval_qubit_checked(mask: u32) -> Option<(u8, bool)> {
    let (mut a, mut b) = (Quad8::ONE, Quad8::ZERO);
    for st in 0..8 {
        if ((mask >> st) & 1) != 0 { b = b.checked_mul(Quad8::ZETA)?; }
        else {
            let (na, nb) = (a.checked_add(b)?.checked_mul(Quad8::IS2)?, a.checked_sub(b)?.checked_mul(Quad8::IS2)?);
            a = na; b = nb;
        }
    }
    let (p0, p1, cr) = (a.conj().checked_mul(a)?, b.conj().checked_mul(b)?, a.conj().checked_mul(b)?);
    let km = cr.k.max(p0.k).max(p1.k);
    let sh = |v: i128, k: u32| Quad8::shl_checked(v, km - k);
    let (bxa, bxb) = (sh(cr.c[0].checked_mul(2)?, cr.k)?, sh(cr.c[1].checked_sub(cr.c[3])?, cr.k)?);
    let (bya, byb) = (sh(cr.c[2].checked_mul(2)?, cr.k)?, sh(cr.c[1].checked_add(cr.c[3])?, cr.k)?);
    let (bza, bzb) = (sh(p0.c[0], p0.k)?.checked_sub(sh(p1.c[0], p1.k)?)?, sh(p0.c[1], p0.k)?.checked_sub(sh(p1.c[1], p1.k)?)?);
    let one = Quad8::shl_checked(1, km)?;
    let lin = |base: i128, sg: [i8; 3], v: [i128; 3]| -> Option<i128> {
        let mut acc = base;
        for i in 0..3 { acc = if sg[i] > 0 { acc.checked_add(v[i])? } else { acc.checked_sub(v[i])? }; }
        Some(acc)
    };
    let sg = [[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]];
    let mut w = [(0i128, 0i128); 4];
    for i in 0..4 {
        w[i] = (lin(one, sg[i], [bxa, bya, bza])?, lin(0, sg[i], [bxb, byb, bzb])?);
    }
    let sb = |x: i128, y: i128| x.checked_sub(y);
    let mut neg = false;
    for &(wa, wb) in w.iter() { if quad2_sign_checked(wa, wb)? < 0 { neg = true; } }
    let mut best = 0u8;
    for i in 1..4 {
        let d = quad2_sign_checked(sb(w[i].0, w[best as usize].0)?, sb(w[i].1, w[best as usize].1)?)?;
        if d > 0 { best = i as u8; }
    }
    Some((best, neg))
}

static ATOMIC_SLOT: AtomicU64 = AtomicU64::new(0);

#[no_mangle]
pub extern "C" fn concordia_reset_pool() { ATOMIC_SLOT.store(0, Ordering::SeqCst); }

#[no_mangle]
pub extern "C" fn concordia_process_slot(
    seed: u64, gate_mask: u32, ba: u8, bb: u8, tier: u8, out_reg: *mut ConcordiaReg64,
) -> u8 {
    if out_reg.is_null() { return 0; }
    let sid = ATOMIC_SLOT.fetch_add(1, Ordering::AcqRel);
    let (sv, neg, qok) = match eval_qubit_checked(gate_mask) { Some((v, n)) => (v, n, true), None => (0u8, true, false) };
    let mut belnap = unsafe { c_belnap_merge(ba, bb) };
    if neg { belnap = unsafe { c_belnap_merge(belnap, 3) }; }
    let base = [((seed & 0xFF) as i64) - 128, (((seed >> 8) & 0xFF) as i64) - 128, (((seed >> 16) & 0xFF) as i64) - 128];
    let res  = [(seed & 0x1F) as i64, ((seed >> 5) & 0x1F) as i64, ((seed >> 10) & 0x1F) as i64];
    let (mut exp, mut con, mut cres) = ([0i64; 3], [0i64; 3], [0i64; 3]);
    unsafe {
        c_lattice_expand(base.as_ptr(), tier, res.as_ptr(), exp.as_mut_ptr());
        c_lattice_contract(exp.as_ptr(), tier, con.as_mut_ptr(), cres.as_mut_ptr());
    }
    let face = unsafe { c_cubesphere_face(exp[0], exp[1], exp[2]) };
    let words = [sid, seed, exp[0] as u64, exp[1] as u64, ((sv as u64) << 8) | (belnap as u64)];
    let m61 = unsafe { c_m61_poly_hash(words.as_ptr(), words.len(), seed ^ 0x9E3779B97F4A7C15) };
    let va48 = (((face as u64) & 0xF) << 31) | (((tier as u64) & 0xFF) << 23) | ((sid & 0x3FFF) << 9);
    let d64 = (m61 & 0x0000_FFFF_FFFF_FFFF) ^ (va48 << 16);
    let p8 = unsafe { c_secded_parity(d64) };
    let mut dec = 0u64;
    let mut tau = unsafe { c_secded_decode(d64, p8, &mut dec) };
    if con != base || dec != d64 || !qok { tau = 0; }
    let e_lead = (m61 & 1) as u8;
    unsafe {
        *out_reg = ConcordiaReg64 {
            slot_id: sid, va48, m61_hash: m61, parity_cw72_lo: d64, parity_cw72_hi: p8,
            belnap_state: belnap, simplex_vertex: sv, cubesphere_face: face,
            mersenne_tier: tier % 7, e_lead, e_trail: e_lead ^ 1, tau_verdict: tau, lattice_xyz: exp,
        };
    }
    tau
}

#[cfg(not(target_arch = "wasm32"))]
#[no_mangle]
pub extern "C" fn concordia_process_batch_mt(
    base_ptr: *mut ConcordiaReg64,
    count: usize,
    seed_base: u64,
    gate_mask: u32,
    tier: u8,
    num_threads: usize,
) -> usize {
    if base_ptr.is_null() || count == 0 { return 0; }
    let threads = num_threads.clamp(1, 16).min(count);
    let chunk = count.div_ceil(threads);
    let base_addr = base_ptr as usize;
    let ok_total = AtomicU64::new(0);

    std::thread::scope(|s| {
        for t in 0..threads {
            let start = t * chunk;
            let end = (start + chunk).min(count);
            if start >= end { continue; }
            let ok_ref = &ok_total;
            s.spawn(move || {
                let mut local_ok = 0u64;
                for i in start..end {
                    let dst = (base_addr + i * core::mem::size_of::<ConcordiaReg64>()) as *mut ConcordiaReg64;
                    let tau = concordia_process_slot(
                        seed_base.wrapping_add((i as u64).wrapping_mul(0x517C_C1B7_2722_0A95)),
                        gate_mask,
                        (i & 3) as u8,
                        ((i + 1) & 3) as u8,
                        tier,
                        dst,
                    );
                    if tau >= 1 { local_ok += 1; }
                }
                ok_ref.fetch_add(local_ok, Ordering::Relaxed);
            });
        }
    });
    ok_total.load(Ordering::Acquire) as usize
}

#[cfg(target_arch = "wasm32")]
use wasm_bindgen::prelude::*;

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen]
pub fn wasm_arbitrate_qubit_simplex(pattern_seed: u64, gate_mask: u32, tier: u8) -> u64 {
    let mut reg = ConcordiaReg64 {
        slot_id: 0, va48: 0, m61_hash: 0, parity_cw72_lo: 0, parity_cw72_hi: 0,
        belnap_state: 0, simplex_vertex: 0, cubesphere_face: 0, mersenne_tier: 0,
        e_lead: 0, e_trail: 1, tau_verdict: 0, lattice_xyz: [0; 3],
    };
    concordia_process_slot(pattern_seed, gate_mask, 2, 1, tier, &mut reg as *mut ConcordiaReg64);
    reg.m61_hash
}
