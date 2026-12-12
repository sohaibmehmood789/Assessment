"""Scheduled refresh worker.

    python -m scraper.scheduler            # run forever, every REFRESH_INTERVAL_MINUTES
    python -m scraper.scheduler --once     # single run (cron / GitHub Actions / Render cron job)
    python -m scraper.scheduler --once --mode live

Runs as its own process (not inside the API) so a slow browser session never
blocks web requests, and so it can be scaled/scheduled independently.
`max_instances=1` + `coalesce=True` guarantee runs never overlap.
"""
import argparse
import logging
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from app.config import get_settings
from app.database import Base, engine

from .pipeline import run_pipeline_sync

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("scraper.scheduler")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--mode", choices=["mock", "live"], default=None)
    args = parser.parse_args()

    Base.metadata.create_all(engine)
    if args.once:
        log.info("result: %s", run_pipeline_sync(args.mode))
        return

    minutes = get_settings().refresh_interval_minutes
    sched = BlockingScheduler(timezone="Asia/Kolkata")
    sched.add_job(
        run_pipeline_sync,
        "interval",
        minutes=minutes,
        kwargs={"mode": args.mode},
        max_instances=1,
        coalesce=True,
        jitter=60,  # don't hit platforms at exactly :00 every time
        next_run_time=datetime.now(),  # run immediately on start
    )
    log.info("price refresh every %d min (mode=%s)", minutes, args.mode or get_settings().scraper_mode)
    sched.start()


if __name__ == "__main__":
    main()
