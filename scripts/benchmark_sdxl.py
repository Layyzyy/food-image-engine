"""Generate exactly the ten approved benchmark dishes using the installed SDXL model."""

import argparse
import json
import sys

from app.config import Settings
from app.services.generation.benchmark import run_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resolution", type=int, default=1024)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--server-pid", type=int, help="ComfyUI PID for sampled resident memory")
    args = parser.parse_args()
    try:
        manifest = run_benchmark(
            Settings.load(), resolution=args.resolution, steps=args.steps, server_pid=args.server_pid,
        )
        counts = {}
        for case in manifest["cases"]:
            counts[case["status"]] = counts.get(case["status"], 0) + 1
        print(json.dumps(counts, indent=2))
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Benchmark paused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
