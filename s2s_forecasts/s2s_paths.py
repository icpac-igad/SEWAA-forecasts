"""Where the S2S (weekly) forecast keeps its data: the same data store as the cGAN forecasts.

Used by run_forecast.py (--accumulation 7d), run_s2s_forecast.py and make_hindcast_forecasts.py,
so the weekly forecast reads and writes the same folders however it is started:

- Local run (.venv): everything under ${STORE:-./store}, a relative STORE resolved against the
  repo root -- forecasts/s2s/{s2s_data,idr_models} and interface/imerg/counts_s2s.
- docker-compose / Cloud Run (the image sets CGAN_DATA_MOUNTED=1): those store folders are
  mounted over the in-repo paths (docker-compose.yml, cloudbuild.yaml), so the in-repo paths
  are used as-is: s2s_forecasts/{s2s_data,idr_models} and interface/data/counts_s2s.

S2S is calibrated against IMERG and doesn't depend on CGAN_DATASET, so its histograms always
go in the IMERG tree. CGAN_S2S_WORK_DIR and CGAN_S2S_COUNTS_DIR override either folder.
"""
import os
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent          # .../s2s_forecasts
PROJECT_ROOT = SCRIPT_DIR.parent                       # .../


def s2s_dirs():
    """Return (work_dir, counts_dir): the downloaded/intermediate s2s_data/ plus the IDR
    models, and the histograms the interface reads."""
    if os.environ.get("CGAN_DATA_MOUNTED", "").lower() in ("1", "true", "yes"):
        work_dir = SCRIPT_DIR
        counts_dir = PROJECT_ROOT / "interface" / "data" / "counts_s2s"
    else:
        store = PROJECT_ROOT / os.path.expanduser(os.path.expandvars(os.environ.get("STORE", "store")))
        work_dir = store / "forecasts" / "s2s"
        counts_dir = store / "interface" / "imerg" / "counts_s2s"
    return (Path(os.environ.get("CGAN_S2S_WORK_DIR", work_dir)),
            Path(os.environ.get("CGAN_S2S_COUNTS_DIR", counts_dir)))
