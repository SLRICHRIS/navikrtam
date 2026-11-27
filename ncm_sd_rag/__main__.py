"""Score one JSON question with navīkṛtam using zero to five ranked passages."""
import argparse
import json
from pathlib import Path
import sys

from . import Selector, __version__

MAX_REQUEST_BYTES = 4 * 1024 * 1024


def _object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="read UTF-8 JSON from this file (default: stdin)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        if args.input is None:
            raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        else:
            with args.input.open("rb") as source:
                raw = source.read(MAX_REQUEST_BYTES + 1)
        if len(raw) > MAX_REQUEST_BYTES:
            raise ValueError("JSON request exceeds 4 MiB")
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
        if not isinstance(record, dict) or set(record) != {"question", "candidates"}:
            raise ValueError("Expected question and candidates")
        prediction = Selector.load().predict(record["question"], record["candidates"])
    except (ValueError, OSError, RecursionError) as exc:
        print(f"Inference failed: {exc}", file=sys.stderr)
        return 2
    ascii_json = (sys.stdout.encoding or "").lower() not in {"utf-8", "utf8"}
    print(json.dumps(prediction, allow_nan=False, ensure_ascii=ascii_json))
    return 0


if __name__ == "__main__":
    sys.exit(main())
