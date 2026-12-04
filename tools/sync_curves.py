"""Keep the Vesta specialization identical to Pallas with its field types swapped."""
import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / "src"
SWAP = {"Fp": "Fq", "Fq": "Fp", "fp_": "fq_", "fq_": "fp_",
        "Pallas": "Vesta", "Vesta": "Pallas"}
TOKENS = re.compile(r"\b(?:Pallas|Vesta|Fp|Fq)\b|\b(?:fp_|fq_)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for suffix in (".mkt", ".spec.mkt"):
        source = (ROOT / ("pallas" + suffix)).read_text()
        expected = TOKENS.sub(lambda m: SWAP[m[0]], source)
        target = ROOT / ("vesta" + suffix)
        if check:
            if target.read_text() != expected:
                raise SystemExit(f"{target.name} differs from its Pallas specialization")
        else:
            target.write_text(expected)


if __name__ == "__main__":
    main()
