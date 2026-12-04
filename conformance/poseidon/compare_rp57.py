"""Compare raw RP57 permutations and persistent transcript state with Iroha Rust."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "group"))
from compare_groups import PRIMES, build_interpreter, rust_reference


def cases():
    for field, prime in enumerate(PRIMES):
        def encode(value):
            return value.to_bytes(32, "little")

        def permutation(name, words):
            return (name, bytes((field,0,3))+b"".join(map(encode,words)))

        def sponge(name, actions):
            steps=b"".join(b"\x00" if a is None else b"\x01"+encode(a) for a in actions)
            return (name,bytes((field,1,len(actions)))+steps)

        for name,state in [
            ("zero",(0,0,0)),("first basis",(1,0,0)),("second basis",(0,1,0)),
            ("third basis",(0,0,1)),("fresh state",(2**64,0,0)),
            ("maximum",(prime-1,prime-1,prime-1)),("high carry",(2**254,2**253,2**252)),
        ]:
            yield permutation(name,state)
        for i in range(12):
            raw=hashlib.shake_256(b"iroha-rp57-states-v1"+bytes((field,i))).digest(96)
            yield permutation(f"pseudorandom {i}",[int.from_bytes(raw[j:j+32],"little")%prime
                                                       for j in range(0,len(raw),32)])
        named=[
            ("no output",[]),("empty",[None]),("repeated empty",[None]*3),
            ("single zero",[0,None]),("full zero rate",[0,0,None]),("odd zero",[0,0,0,None]),
            ("domain/point scalars",[2**64-1,prime-1,2**128+1,None]),
            ("between empty squeezes",[None,5,None,None,7,None]),
            ("alternating rate boundaries",[1,2,None,3,None,4,5,6,7,None,None,8,9,None]),
            ("midpoint squeeze",[1,None,2,None]),("one group",[1,2,None]),
            ("identical leading zero words",[0,None,0,None,None,0,0,None]),
        ]
        for n in [1,2,3,4,5,6,7,8,15,16,17]:
            named.append((f"arity {n}",[(n+i*29) % prime for i in range(n)]+[None]))
        for label,steps in named:
            yield sponge(label,steps)


def read(command, vectors):
    result=subprocess.run(command,input=b"".join(data for _,data in vectors),capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{vectors[0][0]}: "+result.stderr.decode(errors="replace")[:1200])
    rows=result.stdout.splitlines()
    if len(rows)!=len(vectors):raise AssertionError("RP57 answer count")
    return rows


def verify(vectors, expected, actual):
    for (name,input_bytes), r,v in zip(vectors,expected,actual,strict=True):
        if r!=v:
            raise AssertionError(f"RP57 {name}, field {input_bytes[0]}: Rust {r!r}, Makoto {v!r}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu",type=Path,default=shutil.which("kamotsu"))
    parser.add_argument("--iroha",type=Path,required=True)
    parser.add_argument("--makoto",type=Path)
    parser.add_argument("--rust-reference",type=Path)
    parser.add_argument("--interpreter-runner",type=Path)
    parser.add_argument("--backend",choices=["native","interpreter","both"],default="both")
    parser.add_argument("--workers",type=int,default=2)
    args=parser.parse_args()
    if not args.kamotsu or args.workers<=0:
        parser.error("supply a Kamotsu executable and positive worker count")
    tool=Path(args.kamotsu).resolve(strict=True)
    checkout=args.iroha.resolve(strict=True)
    subprocess.run([sys.executable,HERE.parents[1]/"tools/sync_poseidon_tables.py",
                    "--iroha",checkout,"--check"],check=True)
    vectors=list(cases())
    with tempfile.TemporaryDirectory(prefix="makoto-rp57-") as tmp:
        reference=(args.rust_reference.resolve(strict=True) if args.rust_reference else
                   rust_reference(checkout, Path(tmp), HERE/"reference.rs"))
        expected=read([reference],vectors)
        if args.backend in ("native","both"):
            subprocess.run([tool,"--package",HERE,"build"],check=True)
            verify(vectors,expected,read([HERE/"target/debug/rp57_vectors"],vectors))
            print(f"Checked native matched Rust on {len(vectors)} RP57 cases.",flush=True)
        if args.backend in ("interpreter","both"):
            if not args.interpreter_runner and not args.makoto:
                parser.error("supply --makoto or the group conformance --interpreter-runner")
            runner=(args.interpreter_runner.resolve(strict=True) if args.interpreter_runner else
                    build_interpreter(args.makoto.resolve(strict=True),Path(tmp)))
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                out=list(pool.map(lambda v:read([runner,HERE],[v])[0],vectors))
            verify(vectors,expected,out)
            print(f"Interpreter matched Rust on {len(vectors)} RP57 cases.",flush=True)


if __name__=="__main__":
    main()
