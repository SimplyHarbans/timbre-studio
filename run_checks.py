"""Run all local checks without model calls or package installs."""
import subprocess
import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 11):
        sys.exit("Use Python 3.11 or later.")
    root = Path(__file__).resolve().parent
    commands = [
        (".", ["-m", "unittest", "-v", "test_live", "test_recovery"]),
        (".", ["-m", "unittest", "-v", "billing.test_register"]),
        (".", ["-m", "unittest", "-v", "test_pilot"]),
        (".", ["-m", "unittest", "discover", "-s", "routing", "-t", ".", "-v"]),
        ("studio-lab", ["check.py"]),
        ("policy-lab", ["-m", "unittest", "-v"]),
        ("interpret-lab", ["-m", "unittest", "-v"]),
    ]
    for folder, args in commands:
        print(f"\n== {folder} ==", flush=True)
        subprocess.run([sys.executable, "-B", *args], cwd=root / folder, check=True)
    print("\nLocal checks passed. Live model replies have not been evaluated.")


if __name__ == "__main__":
    main()

