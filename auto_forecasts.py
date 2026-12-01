#!/usr/bin/env python
"""Batch forecast generator: the Cloud Run Jobs entrypoint.

Backfills run_forecast.py over a date range for dataset+accumulation "channels"
(imerg-6h, imerg-24h, chirps-24h, rfe-24h, and s2s-7d for the weekly S2S forecast), then
exits. With no --dataset it runs every dataset, and with no --accumulation every
accumulation the dataset supports, so a bare `python auto_forecasts.py` makes all five
channels; Cloud Run passes both, one channel per job. It does not loop or sleep
itself -- Cloud Scheduler re-triggers each channel's job on a cron (see
deploy/setup-cloud-scheduler.sh), one Cloud Run Job per channel, so a slow CHIRPS
run never queues behind IMERG the way start_forecasting.py's single-process,
sequential polling loop would.

Runs of the same channel never overlap: each channel's run holds a per-channel lock
(job_lock.py) and a channel whose lock is held is skipped without being treated as a failure. Cloud Run
starts a new execution on every schedule tick even if the previous one is still busy,
e.g. while IMERG 6h catches up several init times in one execution.

For a docker-compose / always-on deployment, use start_forecasting.py instead --
it polls continuously inside one long-running container per dataset.

    python auto_forecasts.py                        # every dataset and accumulation
    python auto_forecasts.py --accumulation 24h     # IMERG, RFE and CHIRPS 24h
    python auto_forecasts.py --dataset imerg --accumulation 6h
    python auto_forecasts.py --dataset chirps --accumulation 24h --days_to_check 2
    python auto_forecasts.py --dataset s2s          # weekly S2S forecast (7d)
    python auto_forecasts.py --dataset imerg --ensemble_members 50
"""
import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta

from pandas import date_range

from dataset_config import DATASETS
from job_lock import LockHeld, channel_lock

# The weekly S2S forecast isn't a cGAN dataset: it runs one 7d channel of its own
# (run_forecast.py --accumulation 7d), whatever CGAN_DATASET is.
S2S = "s2s"
CHANNEL_ACCUMULATIONS = {**{name: cfg["accumulations"] for name, cfg in DATASETS.items()},
                         S2S: ["7d"]}

# Valid initialisation times per accumulation window (mirrors run_forecast.py's
# resolve_args validation).
VALID_TIMES = {
    "6h": ["0000", "0600", "1200", "1800"],
    "24h": ["0000"],
    "7d": ["0000"],
}

# cGAN ensemble size per forecast; matches ensemble_members in the forecast yaml configs.
DEFAULT_ENSEMBLE_MEMBERS = 1000

# How long after initialisation an IFS run is published upstream (same waits as
# start_forecasting.py). Asking for an init time sooner than this only gets HTTP 404s
# from every mirror and fails the whole execution, so those (date, time) pairs are
# skipped until a later scheduled run.
IFS_AVAILABLE_AFTER = {
    "6h": timedelta(hours=7, minutes=30),
    "24h": timedelta(hours=9, minutes=30),
    "7d": timedelta(hours=12, minutes=30),
}


def gen_forecast_request(
    dataset: str,
    forecast_date: str,
    accumulation: str,
    time: str,
    delete_forecasts: str = "Y",
    ensemble_members: int = DEFAULT_ENSEMBLE_MEMBERS,
) -> bool:
    """Run one run_forecast.py invocation for a single date+time. Returns success."""
    env = os.environ.copy()
    if dataset in DATASETS:
        env["CGAN_DATASET"] = dataset
    # Read by forecast_date.py / forecast_date_MW.py in place of the yaml's ensemble_members.
    env["CGAN_ENSEMBLE_MEMBERS"] = str(ensemble_members)
    params = [
        sys.executable,
        "run_forecast.py",
        "--delete_forecasts",
        delete_forecasts,
        "--date",
        forecast_date,
        "--accumulation",
        accumulation,
    ]
    if accumulation != "7d":
        params += ["--time", time]
    print(f"[{dataset.upper()}] running ({ensemble_members} ensemble members): {' '.join(params)}")
    result = subprocess.run(params, env=env)
    ok = result.returncode == 0
    status = "done" if ok else f"FAILED (exit {result.returncode})"
    print(f"[{dataset.upper()}] {forecast_date} {accumulation} {time}: {status}")
    return ok


def forecast_dates_generator(
    start_date: str | None = None,
    final_date: str | None = None,
    days_to_check: int | None = 2,
    dataset: str = "",
) -> list[str]:
    days_to_check = days_to_check if isinstance(days_to_check, int) else 2
    if start_date is None:
        start_dt = datetime.utcnow() - timedelta(days=days_to_check)
    else:
        try:
            start_dt = datetime.strptime(start_date, "%Y%m%d")
        except Exception as err:
            print(
                f"[{dataset.upper()}] failed to parse start_date {start_date} to a valid date object with error {err}"
            )
            start_dt = datetime.utcnow() - timedelta(days=days_to_check)
            print(f"[{dataset.upper()}] start date defaulting to {days_to_check} days since today -> {start_dt}")

    if final_date is None:
        final_dt = datetime.utcnow()
    else:
        try:
            final_dt = datetime.strptime(final_date, "%Y%m%d")
        except Exception as err:
            print(
                f"[{dataset.upper()}] failed to parse final_date {final_date} to a valid date object with error {err}"
            )
            final_dt = datetime.utcnow()
            print(f"[{dataset.upper()}] final date defaulting to today -> {final_dt}")
    return list(
        sorted(
            [
                dt.strftime("%Y%m%d")
                for dt in date_range(
                    start=start_dt.date(), end=final_dt.date(), freq="D"
                )
            ],
            reverse=True,
        )
    )


def auto_gen_forecasts(
    dataset: str,
    start_date: str | None = None,
    final_date: str | None = None,
    accumulation: str | None = None,
    time: str | None = None,
    days_to_check: int | None = 2,
    delete_forecasts: str | None = "Y",
    ensemble_members: int = DEFAULT_ENSEMBLE_MEMBERS,
) -> bool:
    """Backfill every (date, time) combination for one dataset+accumulation channel.

    accumulation defaults to the dataset's own default accumulation (dataset_config.py).
    time defaults to EVERY init time the accumulation supports (e.g. all four
    0000/0600/1200/1800 slots for 6h), not just one -- matching start_forecasting.py's
    per-slot catch-up behaviour -- unless a specific --time is passed.

    Returns True iff every (date, time) run succeeded; the caller should exit
    non-zero on False so Cloud Run Jobs' retry/alerting sees the failure.
    """
    if dataset not in CHANNEL_ACCUMULATIONS:
        sys.exit(f"[{dataset.upper()}] ERROR: unknown dataset {dataset!r}; pick one of {sorted(CHANNEL_ACCUMULATIONS)}")
    supported = CHANNEL_ACCUMULATIONS[dataset]

    accumulation = accumulation or (DATASETS[dataset]["default_accumulation"] if dataset in DATASETS
                                    else supported[0])
    if accumulation not in supported:
        sys.exit(f"[{dataset.upper()}] ERROR: {dataset} does not support {accumulation!r} accumulations "
                  f"(supports {supported})")

    times = [time] if time else VALID_TIMES[accumulation]
    delete_forecasts = delete_forecasts or "Y"

    print(
        f"[{dataset.upper()}] received request to autogenerate {accumulation} forecasts from "
        f"{start_date} to {final_date} at times {times}"
    )
    forecast_dates = forecast_dates_generator(
        start_date=start_date, final_date=final_date, days_to_check=days_to_check,
        dataset=dataset,
    )
    print(f"[{dataset.upper()}] starting forecasts generation for {' => '.join(forecast_dates)}")

    all_ok = True
    latest_available = datetime.utcnow() - IFS_AVAILABLE_AFTER[accumulation]
    for forecast_date in forecast_dates:
        for t in times:
            if datetime.strptime(forecast_date + t, "%Y%m%d%H%M") > latest_available:
                print(f"[{dataset.upper()}] {forecast_date} {accumulation} {t}: IFS not published "
                      f"yet (available ~{IFS_AVAILABLE_AFTER[accumulation]} after init); skipping")
                continue
            ok = gen_forecast_request(
                dataset=dataset,
                forecast_date=forecast_date,
                accumulation=accumulation,
                time=t,
                delete_forecasts=delete_forecasts,
                ensemble_members=ensemble_members,
            )
            all_ok = all_ok and ok
    return all_ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="""
        Function: Autogenerate cGAN forecasts for each dataset+accumulation channel,
        from a specified start date to a final date, then exit. All parameters are
        optional and can be omitted: with none, every dataset is generated at every
        accumulation and initialisation time it supports.

        Arguments:
            --dataset        - which forecast product to generate: imerg, chirps, rfe, or s2s (weekly).
                                Defaults to every dataset (that supports --accumulation, if given).
            --start_date     - generate forecasts starting from this date. By default, the program uses days_to_check days from the date today.
            --final_date     - generate forecasts from start_date to this date. By default, the program uses the date today.
            --days_to_check  - number of forecasts days to be checked since today. Can be used to dynamically generate start_date and final_date.
            --accumulation   - forecast accumulation period (6h, 24h, or 7d for s2s). Must be one the chosen dataset supports. Defaults to every accumulation each dataset supports.
            --time           - forecast initialization time (0000, 0600, 1200 or 1800). Defaults to every time the chosen accumulation supports.
            --ensemble_members - number of cGAN ensemble members per forecast. Defaults to 1000. Not used by s2s.

        Returns:
            Exit code 0 if every forecast in the range succeeded, 1 otherwise.
        """,
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--dataset",
        help="Forecast product/channel to generate: imerg, chirps, rfe, or s2s (weekly). "
             "Defaults to every dataset.",
        choices=sorted(CHANNEL_ACCUMULATIONS),
        default=None,
    )
    parser.add_argument(
        "--start_date",
        help="Forecasts generation start date in format (YYYYMMDD)",
        default=None,
        type=str,
    )
    parser.add_argument(
        "--final_date",
        help="Forecasts generation start date in format (YYYYMMDD)",
        default=None,
        type=str,
    )
    parser.add_argument(
        "--days_to_check",
        help="Forecast days to be checked",
        default=2,
        type=int,
    )
    parser.add_argument(
        "--accumulation",
        help="How long rainfall is accumulated for (6h, 24h, or 7d). Must be supported by "
             "--dataset. Defaults to every accumulation each dataset supports.",
        choices=sorted(VALID_TIMES),
        default=None,
        type=str,
    )
    parser.add_argument(
        "--time",
        help="Forecast initialisation time (HHMM). Defaults to every time the "
             "chosen accumulation supports.",
        default=None,
        type=str,
    )
    parser.add_argument(
        "--delete_forecasts",
        help="Should forecasts be deleted or not (Y/N)",
        default="Y",
        type=str,
    )
    parser.add_argument(
        "--ensemble_members",
        help=f"Number of cGAN ensemble members per forecast (default: {DEFAULT_ENSEMBLE_MEMBERS}). "
             "Not used by s2s.",
        default=DEFAULT_ENSEMBLE_MEMBERS,
        type=int,
    )
    args = parser.parse_args()
    if args.ensemble_members < 1:
        sys.exit(f"ERROR: --ensemble_members must be at least 1, got {args.ensemble_members}")
    datasets = [args.dataset] if args.dataset else list(CHANNEL_ACCUMULATIONS)
    if args.dataset and args.accumulation and args.accumulation not in CHANNEL_ACCUMULATIONS[args.dataset]:
        sys.exit(f"[{args.dataset.upper()}] ERROR: {args.dataset} does not support {args.accumulation!r} "
                 f"accumulations (supports {CHANNEL_ACCUMULATIONS[args.dataset]})")
    # Every (dataset, accumulation) channel to run: the given ones, else all supported ones.
    channels = [
        (dataset, accumulation)
        for dataset in datasets
        for accumulation in CHANNEL_ACCUMULATIONS[dataset]
        if args.accumulation in (None, accumulation)
        and (args.time is None or args.time in VALID_TIMES[accumulation])
    ]
    print(f"channels to run: {', '.join(f'{d}-{a}' for d, a in channels)}")

    all_succeeded = True
    for dataset, accumulation in channels:
        try:
            with channel_lock(f"{dataset}-{accumulation}"):
                succeeded = auto_gen_forecasts(
                    dataset=dataset,
                    start_date=args.start_date,
                    final_date=args.final_date,
                    time=args.time,
                    accumulation=accumulation,
                    days_to_check=args.days_to_check,
                    delete_forecasts=args.delete_forecasts,
                    ensemble_members=args.ensemble_members,
                )
        except LockHeld as held:
            # Not a failure: the run already in progress covers this channel.
            print(f"[{dataset.upper()}] another {accumulation} run is in progress ({held}); skipping.")
            continue
        all_succeeded = all_succeeded and succeeded
    sys.exit(0 if all_succeeded else 1)
