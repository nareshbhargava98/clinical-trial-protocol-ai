"""Regenerate every bundled synthetic dataset (seeded, deterministic).

Usage: python scripts/generate_synthetic_data.py [output_dir]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ctprotocol import synthetic  # noqa: E402

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else synthetic.DATA_DIR
    for name, path in vars(synthetic.generate_all(out)).items():
        print(f"{name:<17} {path}")
