from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.core.logging import get_logger
from app.jobs.manifest import PipelineMode
from app.jobs.pipeline import run_pipeline


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Market Scenario Engine pipeline.")
    parser.add_argument(
        "--mode",
        choices=[mode.value for mode in PipelineMode],
        default=PipelineMode.DAILY.value,
        help="Pipeline mode: daily, demo, or backfill.",
    )
    parser.add_argument(
        "--manifest-directory",
        type=Path,
        default=None,
        help="Optional override for where pipeline manifests are written.",
    )
    return parser.parse_args()


async def _async_main() -> None:
    args = _parse_args()
    logger = get_logger(job="run_pipeline_cli")
    manifest = await run_pipeline(
        mode=PipelineMode(args.mode),
        manifest_directory=args.manifest_directory,
    )
    logger.info(
        "pipeline_cli_completed",
        mode=manifest.mode,
        manifest_path=manifest.manifest_path,
        summary=manifest.summary,
    )
    print(json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True))


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
