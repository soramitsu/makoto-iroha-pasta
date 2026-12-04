# Pasta fields for Makoto

`iroha_pasta` implements Iroha’s two Pasta prime fields for public verifier
inputs. `pasta_field::Fp` is the Pallas base field and Vesta scalar field.
`pasta_field::Fq` is the Vesta base field and Pallas scalar field. The two
types have private limbs. A caller crosses the field boundary explicitly with
`fp_to_fq` or `fq_to_fp`.

## Field interface

The public operations have matching `fp_` and `fq_` prefixes.

| Operation | Behavior |
| --- | --- |
| `from_repr`, `to_repr` | Decode or encode a 32-byte little-endian integer. Decoding rejects the modulus and every larger input. |
| `from_raw_reduced`, `from_uniform_bytes` | Reduce a 32-byte or 64-byte little-endian integer modulo the destination prime. |
| `zero`, `one`, `from_u64` | Construct the identities or embed an unsigned 64-bit integer. |
| `add`, `sub`, `negate`, `mul`, `square` | Carry out field arithmetic. |
| `pow_vartime`, `invert` | Apply a 256-bit little-endian exponent or compute the multiplicative inverse. Inversion returns `None` for zero. |
| `is_zero`, `is_odd`, `sqrt_with_parity` | Check zero or canonical parity, or recover a root with the requested parity. A nonsquare or an odd root of zero returns `None`. |
| `root_of_unity`, `delta` | Obtain the primitive order-2³² root or the permutation constant 5^(2³²). |

Multiplication uses eight base-2³² words with 64-bit multiply-adds and
Montgomery reduction. Public-input inversion uses Fermat exponentiation.
Tonelli–Shanks produces a square root whose sign is selected using the canonical
low bit, as required for compressed point decoding. Execution time may depend on
the input. This package covers field arithmetic. A PIPA-R verifier also requires
curve arithmetic, transcript and proof-system components.

## Rust correspondence

Iroha’s native PIPA-R transcript reduces the 64-byte verifying-key binding and
maps a base-field challenge into the other field by its canonical integer. The
PLONK verifier computes public evaluation powers, permutation products and
inverses. The point decoder selects a square root by its parity.
[Field definitions](https://github.com/hyperledger-iroha/iroha/blob/89227f74182d469837296ccf2ff4a7c2b44abbef/crates/iroha_pasta/src/field/mod.rs),
[transcript](https://github.com/hyperledger-iroha/iroha/blob/89227f74182d469837296ccf2ff4a7c2b44abbef/crates/iroha_plonk/src/transcript/pipa_r.rs),
[verifier](https://github.com/hyperledger-iroha/iroha/blob/89227f74182d469837296ccf2ff4a7c2b44abbef/crates/iroha_plonk/src/verifier.rs),
[curve encoding](https://github.com/hyperledger-iroha/iroha/blob/89227f74182d469837296ccf2ff4a7c2b44abbef/crates/iroha_pasta/src/curve/mod.rs).

## Tests

```sh
kamotsu test --native
python3 conformance/compare.py --iroha /path/to/iroha --kamotsu /path/to/kamotsu
```

The differential runner builds and links its oracle to the Iroha Rust
workspace’s `iroha_pasta`. It checks the two Makoto execution engines on the
same inputs, including modulus boundaries, cross-field reductions, high-bit
exponents, both square-root signs, nonsquares and deterministic 512-bit inputs.
To reuse an existing build of `conformance/reference.rs`, pass
`--rust-reference /path/to/reference`. Use `--backend interpreter` on hosts
without a native Makoto backend.

## License

[Apache License 2.0](LICENSE)
