//! Emit raw RP57 states and persistent sponge squeezes from the Rust verifier crate.
use iroha_pasta::{
    Fp, Fq,
    poseidon::{PoseidonField, Sponge, permute},
};
use std::io::{self, Read, Write};

fn read_word<F: PoseidonField>(r: &mut impl Read) -> io::Result<F> {
    let mut b = [0; 32];
    r.read_exact(&mut b)?;
    Option::from(F::from_repr(b)).ok_or_else(|| io::Error::other("noncanonical test input"))
}
fn show<F: PoseidonField>(x: F, out: &mut impl Write) -> io::Result<()> {
    for b in x.to_repr() {
        write!(out, "{b},")?;
    }
    Ok(())
}
fn run<F: PoseidonField>(mut input: impl Read, out: &mut impl Write) -> io::Result<()> {
    let mut h = [0; 2];
    input.read_exact(&mut h)?;
    match h {
        [0, 3] => {
            let mut s = [
                read_word::<F>(&mut input)?,
                read_word(&mut input)?,
                read_word(&mut input)?,
            ];
            permute(&mut s);
            for v in s {
                show(v, out)?;
            }
        }
        [1, n] => {
            let mut sponge = Sponge::<F>::new();
            for _ in 0..n {
                let mut tag = [0];
                input.read_exact(&mut tag)?;
                match tag[0] {
                    0 => show(sponge.squeeze(), out)?,
                    1 => sponge.update(&[read_word::<F>(&mut input)?]),
                    _ => panic!("unknown sponge operation"),
                }
            }
        }
        _ => panic!("unknown test frame"),
    }
    writeln!(out)
}
fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut tag = [0u8];
    while input.read(&mut tag)? == 1 {
        match tag[0] {
            0 => run::<Fp>(&mut input, &mut out)?,
            1 => run::<Fq>(&mut input, &mut out)?,
            _ => panic!("unknown test field"),
        }
    }
    Ok(())
}
