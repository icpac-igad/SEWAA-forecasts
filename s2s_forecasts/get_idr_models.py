from pathlib import Path
import subprocess
import zipfile
import shutil
import requests

# Where the IDR models zip is downloaded from, tried in order. The ICPAC data portal copy
# sits next to the CHIRPS/RFE climatology files (see CLIMATOLOGY_URL in ../run_forecast.py).
IDR_MODEL_SOURCES = [
    "https://rain.physics.ox.ac.uk/ICPAC/operational/s2s_forecasts/zipped_files/idr_models.zip",
    "https://icpac-data-portal-8979869085.europe-west1.run.app/cgan-data/climatology-datasets/idr_models.zip",
]
# Consecutive tries without progress per source (each resumes the partial download) before
# moving to the next source
DOWNLOAD_ATTEMPTS = 5
# The ICPAC data portal (Cloud Run) answers HTTP 500 to any response over 32 MiB, so the zip
# is requested as a series of byte ranges no bigger than this (from every source, for simplicity).
CHUNK_BYTES = 16 * 1024 * 1024


def _download_resumable(server, part_path, part_src_path):
    """Download server's file into part_path, resuming a partial download from the same
    source. Returns True once the whole file is there, False if this source failed."""
    if part_path.exists() and (not part_src_path.exists()
                               or part_src_path.read_text().strip() != server):
        part_path.unlink()  # a partial download from another source can't be resumed here
    part_src_path.write_text(server)
    print(f"Downloading {server} ...")
    failures = 0
    while failures < DOWNLOAD_ATTEMPTS:
        have = part_path.stat().st_size if part_path.exists() else 0
        headers = {"Range": f"bytes={have}-{have + CHUNK_BYTES - 1}"}
        try:
            with requests.get(server, stream=True, timeout=120, headers=headers) as r:
                if r.status_code == 416:  # nothing left to fetch
                    return True
                if r.status_code == 404:
                    print(f"{server} not found.")
                    return False
                r.raise_for_status()
                if have and r.status_code != 206:
                    have = 0  # server ignored the range and is sending the whole file: start over
                with open(part_path, "ab" if have else "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
                if "Content-Range" in r.headers:
                    total = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                else:
                    total = int(r.headers.get("Content-Length", 0)) or part_path.stat().st_size
            now = part_path.stat().st_size
            if now >= total:
                return True
            print(f"  {now / 2**20:.0f}/{total / 2**20:.0f} MiB")
            if now > have:
                failures = 0
                continue
            failures += 1
            print(f"Download attempt {failures}/{DOWNLOAD_ATTEMPTS} from {server} made no progress.")
        except (requests.RequestException, ValueError) as e:
            failures += 1
            print(f"Download attempt {failures}/{DOWNLOAD_ATTEMPTS} from {server} interrupted: {e}")
    return False


def idr_models_available(OUT_FOLDER="./idr_models", regionmask_name=''):
    """
    Check whether the idr_models folder contains the expected model files.

    Parameters
    ----------
    OUT_FOLDER : str, optional
        Folder that should contain the model files.
    required_files : list[str] or None, optional
        Specific filenames that must be present. If None, the function checks
        whether the folder contains at least one .joblib file.

    Returns
    -------
    bool
        True if the required model files are present, otherwise False.
    """
    out_dir = Path(OUT_FOLDER)

    if not out_dir.exists():
        return False
    
    folders = [
        f"idr_models_{regionmask_name.split('.')[0]}_{i}wklead" for i in [1,2,3]
    ]

    return all((out_dir / folder).exists() for folder in folders)


def download_idr_models_oxford(OUT_FOLDER="./idr_models", regionmask_name=''):
    """
    Download the idr_models zip (from the Oxford web server, else the ICPAC data portal: see
    IDR_MODEL_SOURCES) and unzip it into OUT_FOLDER if the model files are not already present.

    Parameters
    ----------
    OUT_FOLDER : str, optional
        Directory where the model files should live, by default "./idr_models".

    Returns
    -------
    None
    """
    out_dir = Path(OUT_FOLDER)
    out_dir.mkdir(parents=True, exist_ok=True)

    if idr_models_available(OUT_FOLDER=out_dir, regionmask_name=regionmask_name):
        print(f"Model files already found in {out_dir}. Nothing to download.")
        return

    zip_path = out_dir / "idr_models.zip"
    part_path = out_dir / "idr_models.zip.part"
    # Which source the .part file came from: only that source can resume it
    part_src_path = out_dir / "idr_models.zip.part.src"

    # The zip is ~540 MB and the connection sometimes drops partway, so resume from what
    # is already downloaded (also across runs: the .part file is kept) rather than restart.
    # Each source gets DOWNLOAD_ATTEMPTS tries before the next one is used.
    if not zip_path.exists():
        for server in IDR_MODEL_SOURCES:
            if _download_resumable(server, part_path, part_src_path):
                part_path.rename(zip_path)
                part_src_path.unlink(missing_ok=True)
                break
        else:
            raise RuntimeError(
                f"Could not download the IDR models from {', '.join(IDR_MODEL_SOURCES)} "
                f"({part_path.stat().st_size if part_path.exists() else 0} bytes so far, kept in "
                f"{part_path}); the next run resumes it.")

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(out_dir)
    except zipfile.BadZipFile:
        raise RuntimeError(f"Downloaded {zip_path} is not a valid zip archive; it is deleted "
                           "and downloaded again on the next run.")
    finally:
        print(zip_path)
        zip_path.unlink(missing_ok=True)

    print("Download done.")

    if idr_models_available(OUT_FOLDER=out_dir, regionmask_name=regionmask_name):
        print(f"Model files downloaded and found in {out_dir}.")
        return
    else:
        print(f"Model files were not downloaded successfully. Try again later or check paths.")
        return