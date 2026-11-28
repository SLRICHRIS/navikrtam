"""Check the installed CLI from outside the repository after building a release wheel."""
import json
from importlib.metadata import version
from math import isclose
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run():
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as neutral:
        for example, decision, selected_id in (
            ("wimbledon.json", "selected", "0"), ("request.json", "abstain", None)
        ):
            path = root / "examples" / example
            result = subprocess.run(
                [sys.executable, "-I", "-m", "ncm_sd_rag", "--input", str(path)],
                cwd=neutral, capture_output=True, text=True, timeout=30, check=True,
            )
            data = json.loads(result.stdout)
            inputs = json.loads(path.read_text(encoding="utf-8"))
            probabilities = [c["probability"] for c in data["candidates"]] + [data["null_probability"]]
            assert data["model_id"] == f"navikrtam-1m-v{version('ncm-sd-rag')}", example
            assert (data["decision"], data["selected_id"]) == (decision, selected_id), example
            assert [c["id"] for c in data["candidates"]] == [c["id"] for c in inputs["candidates"]], example
            assert all(0 <= p <= 1 for p in probabilities) and isclose(sum(probabilities), 1, abs_tol=1e-5)
            print(f"{example}: installed package returned {decision}")


if __name__ == "__main__":
    run()
