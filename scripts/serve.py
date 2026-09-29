"""Start the TAAP service.

    python scripts/serve.py                         # demo mode: demo_snapshot/ (frozen real data)
    python scripts/serve.py --data path/to/snapshot # any snapshot built by scripts/make_snapshot.py
    python scripts/serve.py --port 8000

Then open http://127.0.0.1:8000  (API docs: http://127.0.0.1:8000/docs)
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "demo_snapshot"))
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    os.environ["TAAP_DATA"] = args.data
    import uvicorn
    print(f"TAAP service — data: {args.data}")
    uvicorn.run("src.api.app:app", host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
