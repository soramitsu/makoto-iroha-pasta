"""Check Pallas/Vesta codecs and verifier group operations against production Iroha Rust."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import shake_256
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from compare import PRIMES, rust_reference


def word(x):
    return x.to_bytes(32, "little")


def generate():
    for curve, base in enumerate(PRIMES):
        order = PRIMES[1 - curve]
        gen = word(base - 1)
        neg = word((base - 1) | 2**255)
        zero = word(0)
        maximum = word(2**256-1)
        def case(name, op, a=b"", b=b""):
            return (curve, name, op, a, b)
        yield case("generator", 10)
        yield case("identity", 11)
        xs = [0, 1, 2, 3, 4, 5, base-2, base-1, base, base+1, 2**255-1]
        for i in range(12):
            n = int.from_bytes(shake_256(b"iroha-pasta-group-v1" + bytes([curve, i])).digest(32), "little")
            xs.append(n % base)
        for x in xs:
            for sign in (0, 1):
                p = word(x | (sign << 255))
                for op, name in [(0,"full-group decode"),(1,"commitment decode"),(8,"affine coordinates")]:
                    yield case(f"{name} x={x:x} sign={sign}", op, p)
        for point in (zero, gen, neg):
            yield case("identity predicate " + point.hex(), 12, point)
            yield case("negate " + point.hex(), 2, point)
            yield case("double " + point.hex(), 3, point)
            for rhs in (zero, gen, neg):
                yield case("add " + point.hex()+rhs.hex(), 4, point, rhs)
                yield case("equal " + point.hex()+rhs.hex(), 9, point, rhs)
        for x, y in [(0,0),(0,1),(0,2),(1,0),(base-1,2),(base-1,base-2),(base-1,3),
                     (base,2),(base-1,base),(1,base+1)]:
            yield case("affine coordinates constructor", 7, word(x), word(y))
        for scalar in [0,1,2,3,4,5,17,255,256,257,2**64,2**128+3,2**253,order-1,order,order+1,2**256-1]:
            yield case(f"generator times {scalar:x}",5,gen,word(scalar))
        # Both groups have prime order. A canonical positive representative of
        # -1 followed by generator addition must be identity; order itself is
        # a noncanonical scalar. Decode arbitrary x values to exercise subgroup
        # admission independently of points constructed as generator multiples.
        yield case("generator plus its inverse as MSM",6,gen+gen,word(order-1)+word(1))
        for point in (zero, neg):
            for scalar in (0,1,order-1):
                yield case("identity and negative generator multiplication",5,point,word(scalar))
        formats = [
            (b"", b""), (gen, b""), (gen[:-1], zero), (gen+b"x", zero+b"x"),
            (gen, zero), (gen, word(order)), (word(base), zero),
            (zero, word(order-1)), (gen+zero, word(2)+word(3)),
            (gen+neg+gen, word(17)+word(5)+word(9)),
            (gen*4, word(0)+word(1)+word(2)+word(3)),
            (gen*3, word(1)*2+word(order)), (gen+neg+maximum, zero*3),
            (gen*5, word(2**128+1)+word(7)+word(1)+word(19)+word(4)),
            (gen*16, b"".join(word(i) for i in range(16))),
        ]
        for i,(a,b) in enumerate(formats):
            yield case(f"MSM boundaries {i}",6,a,b)
        # x coordinates are independent inputs to both point decoders. Find
        # finite non-generator multiples without relying on Makoto's group law.
        diverse = [word(x) for x in xs if x not in (0,base-1) and x<base
                   and pow((x*x*x+5)%base,(base-1)//2,base)==1][:5]
        for i,p in enumerate(diverse):
            yield case(f"distinct generators sum {i}",4,p,gen)
            yield case(f"arbitrary point multiplication {i}",5,p,word(13+i))
        for i, point in enumerate(diverse[:2]):
            yield case(f"prime-order check on arbitrary point {i}",6,point+point,word(order-1)+word(1))
        yield case("arbitrary on-curve x MSM",6,b"".join(diverse),
                   b"".join(word(i+5) for i in range(len(diverse))))


def stream(cases):
    return b"".join(struct.pack("<BBHH",c,op,len(a),len(b))+a+b for c,_,op,a,b in cases)


def read(command, cases):
    run=subprocess.run(command,input=stream(cases),capture_output=True)
    if run.returncode:
        raise RuntimeError(f"{cases[0][:3]}: "+run.stderr.decode(errors="replace"))
    out=run.stdout.splitlines()
    if len(out)!=len(cases): raise AssertionError("missing group records")
    return out


def match(cases,expected,actual):
    for case,want,got in zip(cases,expected,actual,strict=True):
        if want!=got:
            raise AssertionError(f"{case[:3]}: Rust={want!r} Makoto={got!r}")


def build_interpreter(checkout, work):
    build = subprocess.run(
        ["cargo", "build", "--release", "--locked", "-p", "kamotsu", "--lib",
         "--message-format=json"], cwd=checkout, stdout=subprocess.PIPE, check=True)
    crates = {}
    for line in build.stdout.splitlines():
        event = json.loads(line)
        if event["reason"] == "compiler-artifact" and event["target"]["name"] in ("kamotsu", "makoto_interp"):
            for f in event["filenames"]:
                if f.endswith(".rlib"):
                    crates[event["target"]["name"]] = Path(f)
    if set(crates) != {"kamotsu", "makoto_interp"}:
        raise RuntimeError("missing compiler or interpreter library")
    dst = work / "group-interpreter"
    cmd = ["rustc", "--edition=2024", "-C", "opt-level=2", "-L",
           "dependency=" + str(crates["kamotsu"].parent)]
    for k, path in crates.items():
        cmd += ["--extern", f"{k}={path}"]
    subprocess.run([*cmd, HERE / "interpreter.rs", "-o", dst], cwd=checkout, check=True)
    return dst


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu",type=Path,default=shutil.which("kamotsu"))
    parser.add_argument("--iroha",type=Path)
    parser.add_argument("--makoto",type=Path,help="matching Makoto compiler source checkout")
    parser.add_argument("--interpreter-runner",type=Path,help="prebuilt interpreter.rs for full-width public scalars")
    parser.add_argument("--rust-reference",type=Path)
    parser.add_argument("--backend",choices=["both","native","interpreter"],default="both")
    parser.add_argument("--workers",type=int,default=2)
    args=parser.parse_args()
    if not args.kamotsu or not (args.iroha or args.rust_reference) or args.workers<1:
        parser.error("supply the compiler, Rust checkout or reference executable, and a positive worker count")
    exe=Path(args.kamotsu).resolve(strict=True)
    subprocess.run([sys.executable,HERE.parents[1]/"tools/sync_curves.py","--check"],check=True)
    cases=list(generate())
    with tempfile.TemporaryDirectory(prefix="pasta-group-reference-") as tmp:
        oracle=args.rust_reference.resolve(strict=True) if args.rust_reference else rust_reference(
            args.iroha.resolve(strict=True),Path(tmp),HERE/"reference.rs")
        expected=read([oracle],cases)
        if args.backend in ("both","native"):
            subprocess.run([exe,"--package",HERE,"build"],check=True)
            match(cases,expected,read([HERE/"target/debug/pasta_group_vectors"],cases))
            print(f"Checked native matched Rust on all {len(cases)} curve operations.",flush=True)
        if args.backend in ("both","interpreter"):
            if not args.interpreter_runner and not args.makoto:
                parser.error("full-width interpreter tests require --makoto or --interpreter-runner")
            runner = (args.interpreter_runner.resolve(strict=True) if args.interpreter_runner else
                      build_interpreter(args.makoto.resolve(strict=True), Path(tmp)))
            with ThreadPoolExecutor(max_workers=args.workers) as workers:
                actual=list(workers.map(lambda c: read([runner,HERE],[c])[0],cases))
            match(cases,expected,actual)
            print(f"Interpreter matched Rust on all {len(cases)} curve operations.",flush=True)


if __name__=="__main__":
    main()
