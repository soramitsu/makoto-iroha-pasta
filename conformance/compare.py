"""Compare typed public Pasta field operations against Iroha's Rust verifier crate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import shake_256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PRIMES = (
    2**254 + 45560315531419706090280762371685220353,
    2**254 + 45560315531506369815346746415080538113,
)
MAX = 2**256 - 1
OPS = ("canonical decode", "reduce 256", "reduce 512", "add", "subtract", "multiply",
       "square", "negate", "invert", "exponentiate", "square root with parity", "zero and odd",
       "root of unity", "delta", "cross-field conversion", "from u64", "zero", "one")


def vectors():
    for field, prime in enumerate(PRIMES):
        other = PRIMES[1 - field]
        edges = [0, 1, 2, 5, 2**32 - 1, 2**32, 2**64 - 1, 2**64, 2**128,
                 2**254, prime-1, prime, prime+1, other-1, other, other+1,
                 2*prime, 3*prime, 2**255, MAX]
        pairs = [(x, edges[-i-1]) for i, x in enumerate(edges)]
        pairs += [(prime-1, prime-1), (prime-1, 1), (MAX, MAX), (0, 0), (0, 1), (1, 0)]
        for i in range(48):
            raw = shake_256(b"iroha-pasta-public-verifier-field-v1" + bytes([field, i])).digest(64)
            pairs.append((int.from_bytes(raw[:32], "little"), int.from_bytes(raw[32:], "little")))
        for x, y in pairs:
            for op in range(18):
                if op in (12, 13, 16, 17) and (x, y) != pairs[0]:
                    continue
                yield (field, op, x, y)
        for x, _ in pairs:
            # Both compressed-encoding signs on squares, the known nonsquare 5
            # times nonzero squares, and sign=1 on zero.
            for odd in (0, 1):
                yield (field, 10, x * x % prime, odd)
                yield (field, 10, 5 * x * x % prime, odd)


def wire(records):
    return b"".join(bytes((f, op)) + x.to_bytes(32, "little") + y.to_bytes(32, "little")
                    for f, op, x, y in records)


def rust_reference(checkout, work, source=HERE / "reference.rs"):
    process = subprocess.run(["cargo", "build", "--locked", "-p", "iroha_pasta", "--lib",
                              "--message-format=json"], cwd=checkout, stdout=subprocess.PIPE, check=True)
    artifact = None
    for line in process.stdout.splitlines():
        event = json.loads(line)
        if event.get("reason") == "compiler-artifact" and event["target"]["name"] == "iroha_pasta":
            artifact = next(Path(p) for p in event["filenames"] if p.endswith(".rlib"))
    if artifact is None:
        raise RuntimeError("Cargo did not report the iroha_pasta rlib")
    reference = work / "reference"
    subprocess.run(["rustc", "--edition=2024", "-C", "opt-level=2", "-L",
                    "dependency=" + str(artifact.parent), "--extern", "iroha_pasta=" + str(artifact),
                    source, "-o", reference], cwd=checkout, check=True)
    return reference


def check_type_boundary(kamotsu, work):
    project = work / "invalid-application"
    (project / "src").mkdir(parents=True)
    dependency = os.path.relpath(HERE.parent, project.resolve())
    (project / "Kamotsu.toml").write_text(
        '[package]\nname="invalid_pasta"\nversion="0.1.0"\nedition="2027"\n'
        '[toolchain]\nmakoto="0.1.0"\n'
        f'[dependencies]\niroha_pasta={{path="{dependency}"}}\n')
    cases = [
        ("let x=pasta_field::fp_one(); let y=pasta_field::fq_one(); "
         "let bad=pasta_field::fp_add(x,y);", "E0500"),
        ("let bad=pasta_field::Fp {limbs:[0xffffffffffffffffu64;8]};", "E0333"),
    ]
    for code, diagnostic in cases:
        (project / "src/main.mkt").write_text("fn main() {" + code + "}\n")
        checked = subprocess.run([kamotsu, "--package", project, "check"], capture_output=True)
        if checked.returncode != 1 or diagnostic.encode() not in checked.stderr + checked.stdout:
            raise AssertionError("missing type-boundary diagnostic " + diagnostic)


def run(command, records):
    result = subprocess.run(command, cwd=HERE, input=wire(records), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result.stdout.splitlines()


def check(backend, records, expected, actual):
    if len(actual) != len(records):
        raise AssertionError(f"{backend} returned {len(actual)} records for {len(records)} cases")
    for (f, op, x, y), want, got in zip(records, expected, actual, strict=True):
        if want != got:
            raise AssertionError(f"{backend} in {['Fp','Fq'][f]} {OPS[op]} for "
                                 f"{x:064x}, {y:064x}: Rust {want!r}, observed {got!r}")
    print(f"{backend} matched all {len(records)} Rust field results.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, default=shutil.which("kamotsu"))
    parser.add_argument("--iroha", type=Path, help="Rust Iroha checkout")
    parser.add_argument("--rust-reference", type=Path, help="already linked reference.rs executable")
    parser.add_argument("--backend", choices=["both", "interpreter", "native"], default="both")
    parser.add_argument("--workers", type=int, default=2, help="concurrent interpreter batches")
    args = parser.parse_args()
    if not args.kamotsu or (not args.rust_reference and not args.iroha) or args.workers <= 0:
        parser.error("supply Kamotsu, a Rust checkout or reference binary, and a positive worker count")
    kamotsu = Path(args.kamotsu).resolve(strict=True)
    records = list(dict.fromkeys(vectors()))
    with tempfile.TemporaryDirectory(prefix="makoto-pasta-") as tmp:
        check_type_boundary(kamotsu, Path(tmp))
        reference = (args.rust_reference.resolve(strict=True) if args.rust_reference else
                     rust_reference(args.iroha.resolve(strict=True), Path(tmp)))
        expected = run([reference], records)
        if len(expected) != len(records):
            raise AssertionError("Rust returned the wrong number of field results")
        if args.backend in ("both", "native"):
            subprocess.run([kamotsu, "--package", HERE, "build"], check=True)
            check("Checked native", records, expected, run([HERE / "target/debug/pasta_vectors"], records))
        if args.backend in ("both", "interpreter"):
            # Bound the total VM steps per process for repeated inversions and roots.
            groups = []
            pending = []
            for record in records:
                if record[1] in (8, 9, 10):
                    if pending:
                        groups.append(pending)
                        pending = []
                    groups.append([record])
                else:
                    pending.append(record)
                    if len(pending) == 32:
                        groups.append(pending)
                        pending = []
            if pending:
                groups.append(pending)
            with ThreadPoolExecutor(max_workers=args.workers) as workers:
                chunks = workers.map(lambda g: run([kamotsu, "--package", HERE, "run"], g), groups)
                check("Interpreter", records, expected, [r for chunk in chunks for r in chunk])


if __name__ == "__main__":
    main()
