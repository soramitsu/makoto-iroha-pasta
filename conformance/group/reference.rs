//! Evaluate the Makoto group corpus with the production Iroha Pasta group and MSM.
use iroha_pasta::{
    Ep, Eq, PastaAffine, PastaCurve, PastaField,
    msm::{MemoryBudget, msm_public},
};
use std::io::{self, Read, Write};

fn field<F: PastaField>(b: &[u8]) -> Option<F> {
    Option::from(F::from_repr(b.try_into().ok()?))
}

fn repr<F: PastaField>(x: F) -> [u8; 32] {
    x.to_repr()
}
fn odd<F: PastaField>(x: F) -> bool {
    bool::from(x.is_odd())
}

fn evaluate<C: PastaCurve>(op: u8, a: &[u8], b: &[u8]) -> Option<Vec<u8>> {
    let point = |src: &[u8]| Option::<C>::from(C::from_bytes(src.try_into().ok()?));
    let flag = |v: bool| Some(vec![u8::from(v)]);
    match op {
        0 => Some(point(a)?.to_bytes().to_vec()),
        1 => {
            let p = point(a)?;
            if bool::from(p.is_identity()) {
                None
            } else {
                Some(p.to_bytes().to_vec())
            }
        }
        2 => Some((-point(a)?).to_bytes().to_vec()),
        3 => Some(point(a)?.double().to_bytes().to_vec()),
        4 => Some((point(a)? + point(b)?).to_bytes().to_vec()),
        5 => Some(
            point(a)?
                .mul_vartime(&field::<C::ScalarExt>(b)?)
                .to_bytes()
                .to_vec(),
        ),
        6 => {
            if a.len() % 32 != 0 || b.len() % 32 != 0 {
                return None;
            }
            let points = a
                .chunks_exact(32)
                .map(|x| point(x).map(|p| p.to_affine()))
                .collect::<Option<Vec<_>>>()?;
            let scalars = b
                .chunks_exact(32)
                .map(field::<C::ScalarExt>)
                .collect::<Option<Vec<_>>>()?;
            msm_public::<C>(&scalars, &points, MemoryBudget::DEFAULT)
                .ok()
                .map(|p| p.to_bytes().to_vec())
        }
        7 => {
            let x = field::<C::Base>(a)?;
            let y = field::<C::Base>(b)?;
            let affine = Option::<C::AffineExt>::from(C::AffineExt::from_xy(x, y))?;
            // from_xy admits the affine identity sentinel (0,0).
            if let Some((x, y)) = Option::<(C::Base, C::Base)>::from(affine.coordinates()) {
                let mut compressed = repr(x);
                if odd(y) {
                    compressed[31] |= 128;
                }
                Some(compressed.to_vec())
            } else {
                Some(vec![0; 32])
            }
        }
        8 => {
            let p = point(a)?.to_affine();
            let (x, y) = Option::<(C::Base, C::Base)>::from(p.coordinates())?;
            Some([repr(x), repr(y)].concat())
        }
        9 => flag(point(a)? == point(b)?),
        10 => Some(C::generator().to_bytes().to_vec()),
        11 => Some(C::identity().to_bytes().to_vec()),
        12 => flag(bool::from(point(a)?.is_identity())),
        _ => panic!("unknown group test operation"),
    }
}
fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut tag = [0u8; 1];
    while input.read(&mut tag)? == 1 {
        let mut header = [0u8; 5];
        input.read_exact(&mut header)?;
        let mut a = vec![0; usize::from(u16::from_le_bytes([header[1], header[2]]))];
        let mut b = vec![0; usize::from(u16::from_le_bytes([header[3], header[4]]))];
        input.read_exact(&mut a)?;
        input.read_exact(&mut b)?;
        let value = match tag[0] {
            0 => evaluate::<Ep>(header[0], &a, &b),
            1 => evaluate::<Eq>(header[0], &a, &b),
            _ => panic!("unknown curve"),
        };
        if let Some(bytes) = value {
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
