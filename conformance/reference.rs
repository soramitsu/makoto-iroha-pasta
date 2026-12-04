//! Evaluate public Pasta field operations using Iroha's native verifier field implementation.
use iroha_pasta::{Fp, Fq, PastaField};
use std::io::{self, Read, Write};

fn limbs(bytes: &[u8; 32]) -> [u64; 4] {
    std::array::from_fn(|i| u64::from_le_bytes(bytes[i * 8..i * 8 + 8].try_into().unwrap()))
}

fn apply<F: PastaField, G: PastaField>(op: u8, x: [u8; 32], y: [u8; 32]) -> Option<[u8; 32]> {
    let a = F::from_raw_reduced(limbs(&x));
    let b = F::from_raw_reduced(limbs(&y));
    let value = match op {
        0 => Option::<F>::from(F::from_repr(x))?,
        1 => a,
        2 => {
            let mut wide = [0u8; 64];
            wide[..32].copy_from_slice(&x);
            wide[32..].copy_from_slice(&y);
            F::from_uniform_bytes(&wide)
        }
        3 => a + b,
        4 => a - b,
        5 => a * b,
        6 => a.square(),
        7 => -a,
        8 => Option::<F>::from(a.invert())?,
        9 => a.pow_vartime(limbs(&y)),
        10 => {
            let mut r = Option::<F>::from(a.sqrt())?;
            let odd = y[0] & 1 != 0;
            if bool::from(r.is_odd()) != odd {
                r = -r;
            }
            if bool::from(r.is_odd()) != odd {
                return None;
            }
            r
        }
        11 => F::from(u64::from(bool::from(a.is_zero())) + 2 * u64::from(bool::from(a.is_odd()))),
        12 => F::ROOT_OF_UNITY,
        13 => F::DELTA,
        14 => return Some(G::from_raw_reduced(a.to_canonical_limbs()).to_repr()),
        15 => F::from(limbs(&x)[0]),
        16 => F::ZERO,
        17 => F::ONE,
        _ => panic!("unknown test operation"),
    };
    Some(value.to_repr())
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut field = [0u8; 1];
    while input.read(&mut field)? == 1 {
        let mut op = [0u8; 1];
        let mut x = [0u8; 32];
        let mut y = [0u8; 32];
        input.read_exact(&mut op)?;
        input.read_exact(&mut x)?;
        input.read_exact(&mut y)?;
        let result = match field[0] {
            0 => apply::<Fp, Fq>(op[0], x, y),
            1 => apply::<Fq, Fp>(op[0], x, y),
            _ => panic!("unknown test field"),
        };
        if let Some(bytes) = result {
            for byte in bytes {
                write!(out, "{byte},")?;
            }
            writeln!(out)?;
        } else {
            writeln!(out, "none")?;
        }
    }
    Ok(())
}
