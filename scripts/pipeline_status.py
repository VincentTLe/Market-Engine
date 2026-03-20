from __future__ import annotations

import json
from pathlib import Path

from app.core.config import get_settings
from app.jobs.pipeline import load_pipeline_status


def main() -> None:
    settings = get_settings()
    status = load_pipeline_status(Path(settings.pipeline_manifest_directory))
    print(json.dumps(status, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
