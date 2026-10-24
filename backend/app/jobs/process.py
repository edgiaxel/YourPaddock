"""Run item processing without fetching sources.

    python -m app.jobs.process [--extraction-limit N]

Use after a fetch, or to drain the model queue. Same ``ItemProcessor`` as a refresh.
Prints a one-line JSON summary. Exit 0 on completion, 1 on configuration error.
"""

import argparse
import asyncio
import json
import logging
import sys

from app.ai.factory import build_llm_provider
from app.core.config import settings
from app.db.session import Database
from app.db.url import DatabaseConfigError
from app.services.item_processing import ItemProcessor


async def run_job(extraction_limit: int | None) -> int:
    try:
        database = Database.from_settings(settings)
    except DatabaseConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if database is None:
        print("error: DATABASE_URL is not set.", file=sys.stderr)
        return 1

    processor = ItemProcessor(database, settings, build_llm_provider(settings))
    try:
        report = await processor.process(extraction_limit=extraction_limit)
        print(
            json.dumps(
                {
                    "processed": report.processed,
                    "extracted": report.extracted,
                    "extraction_failures": report.extraction_failures,
                    "extraction_pending": report.extraction_pending,
                    "analysis_error": report.analysis_error,
                    "provider": settings.llm_provider,
                    "model": settings.ollama_model if settings.llm_provider == "ollama" else None,
                }
            )
        )
        return 0
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.process", description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--extraction-limit",
        type=int,
        default=None,
        metavar="N",
        help="Override EXTRACTION_MAX_ITEMS_PER_RUN for this invocation.",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    return asyncio.run(run_job(args.extraction_limit))


if __name__ == "__main__":
    raise SystemExit(main())
