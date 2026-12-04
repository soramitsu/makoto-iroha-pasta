# Pasta arithmetic and RP57 for Makoto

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
the input. The group modules use these field operations for public verifier data.

## Pallas and Vesta

`pallas::Point` has base field `Fp` and scalar field `Fq`. For `vesta::Point`
the two fields are swapped. Both groups have prime order and cofactor one.
The finite affine points satisfy `y² = x³ + 5`. The internal storage uses
homogeneous coordinates. Call `equal` to compare group elements across
different projective representations.

`decode` and `encode` use the 32-byte little-endian x coordinate with the
low bit of y in bit 255. All-zero bytes encode the group identity. The generic
group decoder admits that identity for an undecided folded-generator claim.
`decode_commitment` enforces the nonidentity rule on transcript commitments.
Both reject a noncanonical x and any x without a point. `from_xy` checks the
curve equation, with the pair (0,0) reserved for identity. `coordinates`
returns `None` for identity.

`add` and `double` use complete RCB16 formulas for a = 0.
`mul(point, scalar)` takes a public scalar from the companion Pasta field.
`msm_pair(p, s, q, t)` returns sP + tQ with one shared doubling ladder.
`msm(points, points_len, scalars, scalars_len)` accepts byte prefixes made
of whole 32-byte compressed points and canonical 32-byte scalars, including
an empty pair. It checks all encodings even on zero-weight terms, uses bounded
scratch space, and returns the group sum. These variable-time kernels serve
public inputs. Complete PIPA-R proof verification also requires transcript,
opening-equation and protocol logic.

## RP57 Poseidon

`pasta_poseidon` exposes the Pasta base and scalar field versions of Iroha’s
width-three, rate-two RP57 permutation. Both use four full x⁵ rounds, 57
partial rounds and four more full rounds. Each has its own 195 round constants
and 3×3 MDS matrix. `fp_permute(FpState)` and `fq_permute(FqState)` return
all three state words.

`fp_new()` creates an `FpSponge` with capacity 2⁶⁴ and zero rate words.
`fp_absorb(&mut sponge, element)` absorbs a field element. Two elements fill
a block. `fp_squeeze(&mut sponge)` adds a one at the next rate position,
permutes and returns rate word one. A squeeze at an exact block boundary
adds an empty padded block. Subsequent absorbs and squeezes continue with
the retained state. Use the corresponding `fq_` operations for an `FqSponge`.
Transcript domains, message framing and cross-field conversions belong to
the caller.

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

The group differential uses the same production Rust crate for point decoding,
public scalar multiplication and `msm_public`. It checks both curves, roots
with either sign, canonical identity and scalar boundaries, mismatched MSM
lengths, cancellation, and arbitrary finite x coordinates.

```sh
python3 conformance/group/compare_groups.py --iroha /path/to/iroha \
  --makoto /path/to/matching-makoto --kamotsu /path/to/kamotsu
```

For full-width scalar multiplication, the test links the reference interpreter
with its execution-step allowance raised to 500 million per operation. All
contract and runtime checks stay enabled. The native comparison uses the
ordinary checked executable.

The RP57 runner first checks that the generated constants exactly match the
two pinned Rust binary tables. It then compares all three output words of raw
permutations and the complete sequence of sponge squeezes, including empty
blocks, exact rate boundaries and interleaved updates.

```sh
python3 conformance/poseidon/compare_rp57.py --iroha /path/to/iroha \
  --makoto /path/to/matching-makoto --kamotsu /path/to/kamotsu
```

## Generate Vesta from Pallas

Makoto 0.1 requires concrete functions for each field type. The package derives
`src/vesta.mkt` and `src/vesta.spec.mkt` from their Pallas counterparts by
substituting curve and field names. The manifest pins the WebAssembly tool and
its two inputs by SHA-256. From a fresh checkout, run:

```sh
kamotsu generate --check
```

After editing the Pallas source or spec, review the digest printed by
`kamotsu generate --inputs-digest`, update `inputs_sha256` in `Kamotsu.toml`
and run `kamotsu generate`. The Python reference independently checks both
generated files with `python3 tools/sync_curves.py --check`.

To reproduce `tools/vesta.wasm` from its C source, run the following from the
package root. The pinned bytes were built with Apple Clang 21.0.0
(`clang-2100.4.1.1`) and Rust 1.94.1's LLD 21.1.8.

```sh
build=$(mktemp -d)
host=$(rustc -vV | sed -n 's/^host: //p')
lld="$(rustc --print sysroot)/lib/rustlib/$host/bin/rust-lld"
clang --target=wasm32-unknown-unknown -std=c11 -Oz -Wall -Wextra -Werror \
  -ffreestanding -fno-builtin -nostdlib -c tools/vesta.c -o "$build/vesta.o"
"$lld" -flavor wasm --no-entry --export=generate --export-memory --strip-all \
  -o "$build/vesta.wasm" "$build/vesta.o"
cmp "$build/vesta.wasm" tools/vesta.wasm
```

## License

[Apache License 2.0](LICENSE)
