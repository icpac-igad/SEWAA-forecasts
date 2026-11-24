# Cloud Run deployment

Production runs each forecast **channel** (dataset + accumulation — imerg-6h, imerg-24h,
rfe-24h, chirps-24h, and s2s-7d for the weekly forecast) as its own **Cloud Run Job**,
triggered on a cron by **Cloud Scheduler**. The website (cgan-cms) reads their output from
the same bucket.
This swaps the local docker-compose topology's bind-mounted host directories
(`imerg` / `rfe` / `chirps` + `nginx` in `../docker-compose.yml`) for a GCS bucket
mounted via Cloud Run's native Cloud Storage FUSE volume support — no code changes needed,
`main.py`/`run_forecast.py` just write local files that happen to be backed by GCS.

One job per channel, not one job per dataset, so a slow or failing channel (e.g. CHIRPS
waiting on a slow upstream IFS mirror) never delays or queues behind another (e.g. IMERG's
6h products) — each is an independent Cloud Run Job execution with its own schedule.

IMERG 6h is one job for all four IFS init times (00/06/12/18Z). They arrive about 6h apart,
so a run normally finds one new init time and skips the rest; after an outage it catches up
newest date first, one init time after another. Keeping it to one job means a single process
writes `interface/imerg/IFS_cGAN_counts_6h/available_dates.json`. Parallel per-init-time jobs would
rewrite that index concurrently and drop each other's updates.

### No overlapping runs

Cloud Scheduler starts a new execution every 30 minutes even if the previous one is still
running, and Cloud Run doesn't prevent that. `auto_forecasts.py` therefore holds a
per-channel lock (`../job_lock.py`) for the whole run: an object `locks/<channel>.lock` in the
data bucket (`CGAN_LOCK_BUCKET`), created only if absent, so exactly one execution wins. A run
that finds the lock held logs it and exits 0. The holder refreshes the lock every minute.
A lock not refreshed for 10 minutes (the run was OOM-killed or timed out) is treated as stale
and taken over by the next run. A clean exit or SIGTERM releases it immediately. Without
`CGAN_LOCK_BUCKET` (docker-compose, local runs) the lock is a local `flock`.

## Why Jobs, not an always-on Service

`start_forecasting.py` is an infinite polling loop (`schedule` + `while True`), and Cloud Run
Services expect a container listening on `$PORT` — a permanently-running non-HTTP worker doesn't
fit that model well, and paying for 24/7 idle CPU to run `time.sleep()` is wasteful. `docker-compose.yml`'s
`imerg`/`rfe`/`chirps` services still run `start_forecasting.py` for that always-on
deployment; Cloud Run instead uses `auto_forecasts.py`, a one-shot equivalent scoped to a single
dataset+accumulation channel — it checks the last `--days_to_check` days for missing output and
generates only what's missing (via `run_forecast.py`'s own counts-file check), safe to call
repeatedly. So each Cloud Run Job just calls it once and exits:

```
--command=python --args=auto_forecasts.py,--dataset,imerg,--accumulation,6h
```

Cloud Scheduler re-invokes each job every 30 minutes (s2s-7d hourly) — see
`setup-cloud-scheduler.sh`.

### Weekly (S2S) forecast

`cgan-jobs-s2s-7d` runs `auto_forecasts.py --dataset s2s`, i.e. `run_forecast.py
--accumulation 7d` for each recent date. It downloads the ECMWF sub-seasonal input already
processed by Oxford, calibrates it with IDR models (no cGAN, no TensorFlow inference) and
writes one histogram per lead week (1–3) to `interface/imerg/counts_s2s/<year>/`, with
`available_dates.json` and `region_config.json` beside them. A date whose three histograms
exist is skipped; a date whose input isn't published yet (~12h after initialisation) fails
that run and is retried by the next one. They come from Oxford, or else from the ICPAC data portal
next to the climatology files (`.../cgan-data/climatology-datasets/idr_models.zip`, listed in
`IDR_MODEL_SOURCES` in `../s2s_forecasts/get_idr_models.py`). Oxford's server sometimes drops
the download partway; it resumes (5 tries per source a run, and the partial file is kept for
the next run). The IDR models (`idr_models.zip`, ~540 MB, ~8.7 GB unzipped) are
downloaded into `forecasts/s2s/idr_models/` on the first run and reused afterwards.

## What's here

- `../cloudbuild.yaml` — builds the unified image once (used by every job — `CGAN_DATASET`
  is a runtime env var, not a build arg), then deploys the Cloud Run Jobs in parallel:
  `cgan-jobs-imerg-6h`, `cgan-jobs-imerg-24h`, `cgan-jobs-rfe-24h`, `cgan-jobs-chirps-24h`,
  `cgan-jobs-s2s-7d`. (It no longer deploys the nginx `cgan-data-portal` service.)
- `setup-cloud-scheduler.sh` — one-time (idempotent) setup of one Cloud Scheduler trigger per job.
  It also deletes the per-init-time `cgan-jobs-imerg-6h-{00z,06z,12z,18z}` jobs and their
  triggers from the earlier layout if they still exist. Re-run it after deploying this change.

## Resource sizing (starting defaults — tune from Cloud Monitoring after real usage)

| Job | CPU | Memory | Timeout | Rationale |
|---|---|---|---|---|
| `cgan-jobs-imerg-24h`, `cgan-jobs-rfe-24h`, `cgan-jobs-chirps-24h` | 4 vCPU | 8 GiB | 14400s | CPU-only TensorFlow 2.15 inference, 1000 members x 7 lead days, one process per lead (`forecast_date.py` for IMERG, `forecast_date_MW.py --lead` for RFE/CHIRPS), so `gen.predict()`'s per-call memory growth is freed between leads. Each lead's ensemble goes to the mounted `cGAN_forecasts` bucket folder and is deleted once the histogram counts and ELR outputs exist. IMERG 24h exceeded 3600s at 1000 members (killed at the task timeout on 2026-10-15). RFE/CHIRPS skip leads whose counts already exist, so a run killed at the timeout resumes. |
| `cgan-jobs-imerg-6h` | 4 vCPU | 16 GiB | 14400s | Same inference. Each init time is a separate `run_forecast.py` process, so memory resets between init times, but within one init time all 4 lead times (30/36/42/48h) run in one process (`forecast_date.py`'s loop) and `gen.predict()`'s per-call memory growth (plain Python loop, no `tf.function`/batching) compounds across 4x`ensemble_members: 1000` (`6h_accumulations/cGAN/dsrnngan/forecast.yaml`, kept at 1000 by design). OOM'd in production at 8 GiB; 16 GiB is unverified — check peak memory after the first runs and raise it (with more vCPU, which Cloud Run ties to memory) if a run exits 137. The 4h timeout lets one execution catch up several init times. |
| `cgan-jobs-s2s-7d` | 2 vCPU | 4 GiB | 7200s | No TensorFlow: three small NetCDF downloads, regional means and IDR predictions per day. Each region's model (~120 MB of JSON) is loaded only while it predicts: peak ~2 GB measured locally (13 GB when all 24 of a lead week were loaded at once). Cloud Storage FUSE stages writes in memory, hence the headroom for the first run's zip; the long timeout is for downloading it and unzipping ~8.7 GB into the bucket. Each run then reads ~8.7 GB of models from the bucket (~3 min of compute locally). |

Within a run, `run_forecast.py` lists a forecast for the website (`available_dates.json`) as
soon as all its histograms exist, before ELR and cleanup, so a slow or failing ELR step never
holds back the cGAN maps. A run with missing counts or ELR outputs still finishes the other
steps, keeps the raw ensembles for the retry, and exits non-zero, so the execution shows as
failed in Cloud Run.

`--max-retries=1 --tasks=1 --parallelism=1` on every job matches `auto_forecasts.py`'s
single-process, sequential, idempotent-on-retry behavior — a retry just re-runs it, which
skips whatever already completed and exits non-zero only if a date/time in the range still
failed.

IFS downloads abort a transfer that drops below 1 KB/s for 5 minutes and resume it on a
fresh connection (`CURL_TIMEOUT_ARGS` in `../run_forecast.py`), so a stalled mirror can't
hold up the init times queued behind it.

## Storage layout

One GCS bucket, structured exactly like the local `${STORE}` root in `../docker-compose.yml`/
`.env.example` — two top-level prefixes, `interface/` and `forecasts/`, with dataset (and for
`forecasts/`, accumulation period) as subdirectories under each:

```
gs://<bucket>/interface/imerg/{IFS_cGAN_counts_6h,IFS_cGAN_counts_24h,ELR_predictions,counts_s2s}/...
gs://<bucket>/interface/rfe/IFS_cGAN_counts_24h/...
gs://<bucket>/interface/chirps/IFS_cGAN_counts_24h/...
gs://<bucket>/forecasts/imerg/6h/cGAN_forecasts/...
gs://<bucket>/forecasts/imerg/24h/cGAN_forecasts/...
gs://<bucket>/forecasts/rfe/24h/cGAN_forecasts/...
gs://<bucket>/forecasts/chirps/24h/cGAN_forecasts/...
gs://<bucket>/forecasts/IFS_6h_forecast_data/...        # IMERG 6h input
gs://<bucket>/forecasts/IFS_24h_forecast_data/...       # shared by all three 24h jobs
gs://<bucket>/forecasts/s2s/{s2s_data,idr_models}/...   # weekly input and IDR models
gs://<bucket>/locks/...                                 # job_lock.py
```

Each Cloud Run Job mounts only the `only-dir` prefixes it needs via GCS FUSE
(`--add-volume ... mount-options=only-dir=<prefix>;implicit-dirs`).

### Shared 24h IFS input

`cgan-jobs-imerg-24h`, `cgan-jobs-rfe-24h` and `cgan-jobs-chirps-24h` all read the same
`IFS_<date>_00Z.nc`, so they mount one prefix, `forecasts/IFS_24h_forecast_data`, and
the file is downloaded once. The three triggers fire at the same moment, so
`run_forecast.py:download_ifs_data` takes a per-file lock (`locks/ifs-24h-<date>-00z.lock`,
via `job_lock.wait_for_lock`). The first job downloads; the others poll until the file is
valid and use it. A lock left by a killed download goes stale after 3 minutes. If the wait
times out (30 minutes) or the lock can't be taken, a job downloads anyway. The temp file +
rename means nobody reads a half-written file, so the worst case is a duplicate download.
In docker-compose the lock is an `flock` in the shared folder's `.locks/` subdirectory.

Nothing deletes IFS files. If the full archive isn't needed, add a bucket lifecycle rule on
`forecasts/IFS_24h_forecast_data/`; the per-dataset jobs no longer own the files individually.

#### One-off migration from per-dataset IFS folders

Before this change each 24h job kept its own copy under `forecasts/<dataset>/24h/IFS_forecast_data`.
Copy them into the shared prefix **before** deploying (rsync skips files already copied):

```bash
BUCKET=cgan-cloud-run   # _FORECAST_DATA_BUCKET
for ds in imerg rfe chirps; do
  gcloud storage rsync -r \
    gs://$BUCKET/forecasts/$ds/24h/IFS_forecast_data \
    gs://$BUCKET/forecasts/IFS_24h_forecast_data
done
```

Then deploy, and check that one run of each 24h job logs `already exists and is valid`
(or `downloaded by another job`) for the same file. After that, remove the old copies:

```bash
for ds in imerg rfe chirps; do
  gcloud storage rm -r gs://$BUCKET/forecasts/$ds/24h/IFS_forecast_data
done
```

On a docker-compose host, do the same with the local `${STORE}` folders:
`rsync -a ${STORE}/forecasts/{imerg,rfe,chirps}/24h/IFS_forecast_data/ ${STORE}/forecasts/IFS_24h_forecast_data/`
(one source at a time), then delete the three old folders. If `RFE_IFS_24h_FORECASTS_DIR` or
`CHIRPS_IFS_24h_FORECASTS_DIR` is set in `.env`, remove it: compose no longer reads them, and
`IFS_24h_FORECASTS_DIR` now sets the shared folder.

### Consumers of `interface/`

- **cgan-cms** (the public site, `../cgan-cms`) mounts `interface/{imerg,rfe,chirps}`
  read-only on its own Cloud Run service and serves them same-origin at `/data/`,
  `/data/rfe/`, `/data/chirps/`, at the same mount points as `cgan-data-portal` below
  (`/opt/interface/{counts,rfe-counts,chirps-counts}`). Its `cloudbuild.yaml` uses the same
  substitution names as this one (`_AR_DEPLOY_REGION`, `_AR_PROJECT_ID`, `_AR_REPOSITORY`,
  `_FORECAST_DATA_BUCKET`): give both triggers the same values. It no longer uses the old
  `icpac-data-portal…/cgan-data/` URL.
- **`cgan-data-portal`** (this repo's nginx image) serves the same three prefixes read-only at
  the same paths, with `Access-Control-Allow-Origin: *`, for any other consumer. It is
  data-only on Cloud Run: `/` returns 404, because `WEB_UPSTREAM` is unset there (in
  docker-compose it proxies `/` to the FastAPI `web` service, see
  `../configs/40-web-proxy.sh`).

#### Rolling out the `IFS_cGAN_counts_*` folder names

The histogram folders were renamed from `counts_6h`/`counts_24h` to
`IFS_cGAN_counts_6h`/`IFS_cGAN_counts_24h`. Each job moves its own channel's old folder on its
first run after deploying (`run_forecast.py` → `../rename_counts_folders.py`), and cgan-cms
reads only the new names from the matching release. To keep the gap short, deploy both,
then start each cGAN job once instead of waiting for its trigger:

```bash
for ch in imerg-6h imerg-24h rfe-24h chirps-24h; do
  gcloud run jobs execute cgan-jobs-$ch --region=$REGION --async
done
```

or migrate the whole bucket at once from a workstation (copy, then delete the old folders):
`python rename_counts_folders.py --gcs <bucket> --dry-run`, then without `--dry-run`.

The ELR climatology (`../ELR/climatological_exceedances`) is static repo data, not job output.
Both consumers expect it at `interface/imerg/staticELR_climate/`, so upload it once:

```bash
gcloud storage rsync ELR/climatological_exceedances gs://<bucket>/interface/imerg/staticELR_climate
```

## Before first deploy

Fill in / confirm:
- `_AR_DEPLOY_REGION` (default: the build's `LOCATION`, so run regional builds or triggers; a
  `global` build has no usable region) and `_AR_PROJECT_ID` (default: the build's project)
- `_FORECAST_DATA_BUCKET` (default `cgan-cloud-run`): create the bucket (the prefixes above are
  created by the jobs on first write) and set the same value on cgan-cms' trigger
- The Artifact Registry repo `_AR_REPOSITORY` (default `cloud-run-source-deploy`) in
  `_AR_DEPLOY_REGION`
- The jobs' runtime service account needs `roles/storage.objectAdmin` on the bucket;
  cgan-cms' and the data portal's need `roles/storage.objectViewer`
- A service account for Cloud Scheduler with `roles/run.invoker` on each Cloud Run Job
  (`SCHEDULER_SA` in `setup-cloud-scheduler.sh`)
- `../datasets/shared/{elev.nc,lsm.nc}` are present in the repo (shared by all three
  datasets) — no action needed.
- The climatology files are too big for git. Copy them in before building the image:
  `RFE_climatology_meansd_doy.nc` into `../datasets/rfe/climatology/` and
  `CHIRPS_climatology_meansd_doy.nc` into `../datasets/chirps/climatology/`, both from
  https://icpac-data-portal-8979869085.europe-west1.run.app/cgan-data/climatology-datasets/.
  If the image lacks them, `cgan-jobs-rfe-24h` and `cgan-jobs-chirps-24h` download them from
  there at the start of every execution (a job's disk doesn't outlive it), which adds
  ~200–250 MB of transfer per run. If that download fails, the job logs a warning and fills
  the climatology channels with zeros.
- Upload the weekly S2S models zip, `idr_models.zip` from
  https://rain.physics.ox.ac.uk/ICPAC/operational/s2s_forecasts/zipped_files/idr_models.zip
  (~540 MB), to the same `climatology-datasets/` folder, so `cgan-jobs-s2s-7d` can fall back
  to it when Oxford is unreachable. Keep the file name; replace it whenever Oxford publishes
  new models.
