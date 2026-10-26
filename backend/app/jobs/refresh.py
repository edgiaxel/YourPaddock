"""Internal entry point for scheduled refreshes (cron, GitHub Actions, Render Cron Job).

    python -m app.jobs.refresh [--trigger scheduled|manual|startup] [--source SLUG ...]

Runs exactly the same pipeline as ``POST /api/v1/refresh`` (``RefreshService``), straight against
the database, and prints a one-line JSON summary (no secrets). Exit codes let a scheduler react:

    0  success            2  partial_success (some source failed/incomplete)
    1  failed / error     3  skipped: another refresh is already running
"""

import argparse
import asyncio
import json
import logging
import sys

from app.core.config import settings
from app.db.enums import RefreshStatus, RefreshTrigger
from app.db.repositories import refresh_runs as runs_repo
from app.db.session import Database
from app.db.url import DatabaseConfigError
from app.schemas.refresh import RefreshRunRead
from app.services.refresh_service import (
    RefreshAlreadyRunningError,
    RefreshService,
    UnknownSourceError,
    build_refresh_service,
)

EXIT_CODES = {
    RefreshStatus.SUCCESS: 0,
    RefreshStatus.PARTIAL_SUCCESS: 2,
    RefreshStatus.FAILED: 1,
}


def build_service(database: Database) -> RefreshService:
    return build_refresh_service(database, settings)


async def run_job(trigger: RefreshTrigger, source_slugs: list[str] | None) -> int:
    try:
        database = Database.from_settings(settings)
    except DatabaseConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if database is None:
        print("error: DATABASE_URL is not set.", file=sys.stderr)
        return 1

    service = build_service(database)
    try:
        service.validate_slugs(source_slugs)
        run_id = await service.start(trigger)
        await service.execute(run_id, source_slugs=source_slugs)
        if service.pulse_task is not None:
            await service.pulse_task
        async with database.session_scope() as session:
            run = await runs_repo.get_run_with_sources(session, run_id)
            read = RefreshRunRead.from_run(run)
        print(json.dumps(read.model_dump(mode="json")))
        return EXIT_CODES.get(read.status, 1)
    except RefreshAlreadyRunningError:
        print("skipped: another refresh is already running.", file=sys.stderr)
        return 3
    except UnknownSourceError as exc:
        print(f"error: unknown source(s): {exc}", file=sys.stderr)
        return 1
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.refresh", description=__doc__.split("\n\n")[0])
    parser.add_argument("--trigger", choices=[t.value for t in RefreshTrigger], default=RefreshTrigger.SCHEDULED.value)
    parser.add_argument("--source", action="append", dest="sources", metavar="SLUG",
                        help="Only refresh this source (repeatable). Default: all enabled sources.")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    return asyncio.run(run_job(RefreshTrigger(args.trigger), args.sources))


if __name__ == "__main__":
    raise SystemExit(main())
