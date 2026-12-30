"""Draw conc.png with the server's own tools: simulate, then analyze_okl.

    pip install operantkit-mcp
    python docs/assets/make_record.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from operantkit_mcp.okl_tools import analyze_okl
from operantkit_mcp.simulate import simulate

SOURCE = 'Conc(VI 30-s, VI 60-s, COD=2-s) @algorithm("fleshler-hoffman", seed=1)'


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        log = str(Path(folder) / "conc.okl")
        result = simulate(SOURCE, exit_time=1800, output_path=log)
        analyze_okl(log, png_path=str(Path(__file__).with_name("conc.png")))
    print(result.responses_per_operandum, result.reinforcers_per_operandum)


if __name__ == "__main__":
    main()
