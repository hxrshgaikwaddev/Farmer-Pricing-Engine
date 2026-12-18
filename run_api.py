"""Development server entrypoint for the Farmer Pricing Engine API.

Run with the project virtual environment interpreter:
    .venv\\Scripts\\python.exe run_api.py
"""

from pathlib import Path
import sys

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from pricing_engine.api import create_app  # noqa: E402

if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=False)
