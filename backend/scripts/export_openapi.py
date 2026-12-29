"""Write the API's OpenAPI schema to a file (default: frontend/src/api/generated/openapi.json).

    python scripts/export_openapi.py [output-path]

No database or secrets are needed: the schema is built from the route and model definitions.
Keys are sorted so the output only changes when the API does.
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("ENV", "development")

from app.main import create_app

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
DEFAULT = FRONTEND / "src" / "api" / "generated" / "openapi.json"


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    out.parent.mkdir(parents=True, exist_ok=True)
    schema = create_app().openapi()
    out.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(schema['paths'])} paths)")  # noqa: T201


if __name__ == "__main__":
    main()
