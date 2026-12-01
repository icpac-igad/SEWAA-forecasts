# SEWAA Forecasts

> **Research software.** The forecast models in this project are **experimental and under
> active research**. Their forecasts have not been fully validated and should not be used
> on their own to make decisions. For official forecasts, use your national meteorological
> service.

This project produces **experimental rainfall forecasts for East Africa**, covering the
ICPAC region: Burundi, Djibouti, Eritrea, Ethiopia, Kenya, Rwanda, Somalia, South Sudan,
Sudan, Tanzania and Uganda. It is developed by ICPAC and the University of Oxford as part
of the SEWAA project.

It takes the global weather forecast from ECMWF (called **IFS**) and refines it for East
Africa using a research machine-learning model (a **cGAN**). The result is a set of maps
of how likely rain is across the region for the next few days, which you can explore in
your web browser.

## Contents

- [Words used in this guide](#words-used-in-this-guide)
- [Install Git and Docker](#install-git-and-docker)
  - [Install Git](#install-git)
  - [Install Docker](#install-docker)
- [Easy setup with Docker (recommended for beginners)](#easy-setup-with-docker)
- [Advanced setup with Python](#advanced-setup-with-python)
  - [Install](#install)
  - [Make forecasts](#make-forecasts)
  - [Weekly (S2S) forecasts](#weekly-s2s-forecasts)
  - [View the forecasts](#view-the-forecasts)
- [Using the forecast page](#using-the-forecast-page)
  - [The regional (ELR) page](#the-regional-elr-page)
- [Where your data is saved](#where-your-data-is-saved)
- [Asking the web server to make a forecast](#asking-the-web-server-to-make-a-forecast)
- [Updating to a newer version](#updating-to-a-newer-version)
- [Troubleshooting](#troubleshooting)
- [What's in this folder](#whats-in-this-folder)
- [More information](#more-information)

---

## Words used in this guide

| Word | Meaning |
|------|---------|
| **Dataset** | Which rainfall observations the model learned from: **IMERG** (satellite), **CHIRPS** or **RFE**. Each gives a slightly different forecast. |
| **Accumulation** | How much rain is added up in each map: **6h** (per 6 hours), **24h** (per day) or **7d** (per week, the [weekly forecast](#weekly-s2s-forecasts)). IMERG has 6h and 24h; CHIRPS and RFE are 24h only. |
| **S2S** | *Sub-seasonal to seasonal*: the weekly (7d) forecast for weeks 1–3 ahead, made from ECMWF's extended-range forecast. It doesn't use the cGAN. |
| **Initialisation time** | When the weather forecast started (in UTC). 24h and 7d forecasts start at `0000`; 6h forecasts can start at `0000`, `0600`, `1200` or `1800`. |
| **Store** | The one folder where all the forecast data is saved. By default this is the `store` folder in this project. |

Which setup should I use?

- **New to this, or just want to see forecasts?** Use [Docker](#easy-setup-with-docker).
  You only install one program, run a few commands, and forecasts are made for you
  automatically.
- **Developing the code, or need to choose exactly which forecasts are made?** Use the
  [Python setup](#advanced-setup-with-python).

---

## Install Git and Docker

| Setup | Git | Docker |
|-------|-----|--------|
| [Docker](#easy-setup-with-docker) | Recommended (makes [updating](#updating-to-a-newer-version) easy) | Required |
| [Python](#advanced-setup-with-python) | Required | Not needed |

All commands below are typed in a terminal: on macOS open *Terminal* (in
Applications → Utilities); on Windows open *PowerShell* from the Start menu; on Linux use any
terminal. Commands that start with `sudo` ask for your password.

### Install Git

Git downloads the code and keeps it up to date. Check whether it is already installed:

```bash
git --version
```

If that prints a version (e.g. `git version 2.43.0`), you already have it. Otherwise:

| System | How to install |
|--------|----------------|
| macOS | Run `xcode-select --install` and click **Install** in the window that opens (this also installs the C++ compiler the Python setup needs). Or, with [Homebrew](https://brew.sh): `brew install git` |
| Windows 10 / 11 | Run `winget install --id Git.Git -e --source winget` in PowerShell, or download the installer from https://git-scm.com/download/win and keep the default options. This also installs **Git Bash**, a Linux-style terminal. |
| Ubuntu / Debian | `sudo apt update && sudo apt install -y git curl` |
| Fedora / RHEL / Rocky | `sudo dnf install -y git curl` |

Close and reopen the terminal, then check again with `git --version`.

Git also needs to know your name before you can commit changes (not needed just to make
forecasts or run Docker):

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

### Install Docker

Docker runs the whole system in containers, so you don't install Python yourself. On
Windows and macOS you install **Docker Desktop**; on Linux you install **Docker Engine**
with the **Compose plugin** (Docker Desktop for Linux also works, but isn't needed).

#### Windows 10 / 11

Docker Desktop needs 64-bit Windows 10 (version 22H2) or Windows 11, and runs on top of
**WSL 2** (Windows Subsystem for Linux).

1. **Turn on WSL 2.** Open PowerShell **as administrator** (right-click PowerShell →
   *Run as administrator*) and run:
   ```powershell
   wsl --install
   ```
   Restart the computer when asked. If WSL is already installed, run `wsl --update` instead.
2. **Install Docker Desktop**, either with
   `winget install -e --id Docker.DockerDesktop` or by downloading it from
   https://www.docker.com/products/docker-desktop. Keep **Use WSL 2 instead of Hyper-V**
   ticked during installation.
3. **Start Docker Desktop** from the Start menu, accept the terms, and wait until it says
   *Engine running* (bottom left).
4. **Give Docker enough memory.** With WSL 2, Docker's memory is set by WSL, not in Docker
   Desktop. By default WSL may use only half your RAM. To raise it, create a file called
   `.wslconfig` in your user folder (`C:\Users\<you>\`) containing:
   ```ini
   [wsl2]
   memory=16GB
   ```
   then run `wsl --shutdown` in PowerShell and start Docker Desktop again.

If Docker Desktop says virtualisation is disabled, turn on *Intel VT-x* / *AMD-V* (often
called *Virtualization Technology* or *SVM*) in the computer's BIOS/UEFI settings.

#### macOS

1. **Check your chip:** Apple menu → **About This Mac**. *Chip: Apple M…* means Apple
   silicon; *Processor: Intel* means Intel.
2. **Install Docker Desktop**: download the matching version from
   https://www.docker.com/products/docker-desktop, open the `.dmg` and drag Docker into
   Applications. Or, with [Homebrew](https://brew.sh): `brew install --cask docker`.
   Docker Desktop supports the current and two previous major versions of macOS.
3. **Start Docker** from Applications, accept the terms, and wait for the whale icon in the
   menu bar to stop animating.
4. **Give Docker enough memory:** Docker Desktop → **Settings → Resources** → set
   **Memory** to 16 GB or more (and leave some for macOS), then **Apply & restart**.

#### Linux

Install Docker Engine and the Compose plugin from Docker's own packages. The quickest way,
for Ubuntu, Debian, Fedora, RHEL and similar, is Docker's install script:

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
```

(For step-by-step instructions per distribution, see https://docs.docker.com/engine/install/.)
Avoid the older `docker.io` / `docker-compose` packages from your distribution: they may not
include `docker compose`, which this guide uses.

Then start Docker, start it at every boot, and let your user run it without `sudo`:

```bash
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
```

**Log out and back in** (or restart) so the group change takes effect. On Linux there is no
memory setting: containers use the computer's memory directly, up to `CGAN_MEM_LIMIT`
(see [Optional settings](#optional-settings)).

#### Check that Docker works

On any system, in a new terminal:

```bash
docker --version
docker compose version
docker run --rm hello-world
```

The last command should print *Hello from Docker!*. If any of these fail, see
[Troubleshooting](#troubleshooting).

---

## Easy setup with Docker

Docker runs the whole system for you in the background: it makes new forecasts
automatically and serves the website. You don't need to install Python or anything else.

### What you need

- A computer with **at least 16 GB of memory (RAM)** and about **30 GB of free disk space**
  (the weekly forecast's models alone take about 9 GB)
- An internet connection. The forecast input data is downloaded automatically, and no
  account or password is needed.

### Steps

1. **Install Docker** and give it 16 GB of memory or more, following
   [Install Docker](#install-docker) for your system. Make sure it is running
   (`docker run --rm hello-world` works).

2. **Download this project.** Open https://github.com/icpac-igad/SEWAA-forecasts, click the
   green **Code** button, then **Download ZIP**, and unzip it. (If you have
   [Git](#install-git): `git clone https://github.com/icpac-igad/SEWAA-forecasts.git`. Git
   makes [updating](#updating-to-a-newer-version) easier later.)

3. **Open a terminal in the project folder** (macOS: *Terminal*; Windows: *PowerShell*;
   Linux: any terminal; then type `cd ` followed by the folder's path).

4. **Start the website and IMERG forecasts:**
   ```bash
   docker compose up -d --build web imerg nginx
   ```
   The first time, this takes 15–30 minutes to set things up. After that it starts in
   seconds.

5. **Open http://localhost** in your browser and click through to the forecasts.

The system now checks for new weather data every 15 minutes and makes any forecasts that
are missing from the last 2 days. The `imerg` service also makes the
[weekly (S2S) forecasts](#weekly-s2s-forecasts); the first one downloads about 540 MB of
models, so it takes longer. Making forecasts is slow, so the first ones can take a
while to appear. You can watch progress with:

```bash
docker compose logs -f imerg
```

### Everyday commands

```bash
docker compose up -d web imerg nginx        # start (after a restart, for example)
docker compose down                          # stop everything
docker compose logs -f imerg                 # watch IMERG forecasts being made
```

### Adding RFE and CHIRPS forecasts

Each dataset has its own forecasting service: `imerg`, `rfe` and `chirps`. Every one of
them needs a lot of memory, so start with IMERG and add the others only if your computer
can handle it:

```bash
docker compose up -d rfe chirps              # add RFE and CHIRPS
docker compose up -d --build                 # or: start everything at once
```

RFE and CHIRPS also need a climatology file (long-term daily rainfall averages, about
200–250 MB each), which is too big to keep in the code. Each service downloads its file
from the [ICPAC data portal](https://icpac-data-portal-8979869085.europe-west1.run.app/cgan-data/climatology-datasets/)
before its first forecast. To skip that download, put the files in
`datasets/rfe/climatology/` and `datasets/chirps/climatology/` before building.

### Optional settings

To change settings, such as where data is saved, copy the settings file and edit it:

```bash
cp .env.example .env
```

The most useful settings are:

- **`STORE`:** where forecasts are saved (e.g. a larger disk). See
  [Where your data is saved](#where-your-data-is-saved).
- **`CGAN_MEM_LIMIT`:** the memory limit for each service (default `16g`).

For running on Google Cloud (Cloud Run Jobs), see [deploy/README.md](deploy/README.md).

---

## Advanced setup with Python

Run the project directly on your computer. Use this to develop the code, to make specific
forecasts by hand, or to run without Docker.

### Install

You need a computer with Linux, macOS or Windows, 16 GB of RAM and about 20 GB of free
disk space (10 GB without the weekly forecast), plus a terminal (macOS: *Terminal*;
Windows: *PowerShell*; Linux: any terminal).

First [install Git](#install-git) (Docker is not needed). The uv installer in step 2 also
needs `curl`, which macOS and Windows already have (on Linux it is installed by the Git
commands).

#### Install the project

1. **Download the code:**
   ```bash
   git clone https://github.com/icpac-igad/SEWAA-forecasts.git
   cd SEWAA-forecasts
   ```
   Every command below is run **from inside this project folder**.

2. **Install uv**, a tool that installs the right Python version and all the packages the
   project needs (more options at https://docs.astral.sh/uv/getting-started/installation/):

   macOS / Linux:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   Windows (PowerShell):
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   Close and reopen the terminal afterwards, then check with `uv --version`.

3. **Install Python 3.11.** The project needs exactly Python 3.11 (TensorFlow 2.15 has no
   packages for newer versions). uv downloads its own copy, separate from any Python already
   on the computer:
   ```bash
   uv python install 3.11
   ```

4. **Create the virtual environment** (a `.venv` folder inside the project) with Python 3.11:
   ```bash
   uv venv --python 3.11
   ```
   If a `.venv` folder already exists from an earlier install, recreate it with
   `uv venv --python 3.11 --clear`.

5. **Activate the environment.** Do this every time you open a new terminal:

   | System and terminal          | Command                         |
   |------------------------------|---------------------------------|
   | macOS / Linux (bash, zsh)    | `source .venv/bin/activate`     |
   | macOS / Linux (fish)         | `source .venv/bin/activate.fish`|
   | Windows (PowerShell)         | `.venv\Scripts\Activate.ps1`    |
   | Windows (Command Prompt)     | `.venv\Scripts\activate.bat`    |
   | Windows (Git Bash)           | `source .venv/Scripts/activate` |

   Your prompt now starts with `(.venv)`, and `python --version` shows `Python 3.11.x`.
   To leave the environment, run `deactivate`.

   If PowerShell refuses with "running scripts is disabled on this system", allow scripts for
   your user once, then activate again:
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```

6. **Install the project** into the environment (15–30 minutes the first time):
   ```bash
   uv sync
   ```
   On Windows, TensorFlow has very long file paths. If this fails with "filename too long" or
   "No such file or directory", move the project to a short folder such as `C:\cgan`, or turn
   on long paths (in PowerShell run as administrator:
   `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`,
   then restart), and run `uv sync` again.

   Only if you will retrain the weekly (S2S) models: `uv sync --extra s2s-training` also
   installs `isodisreg` (built from `s2s_forecasts/isodisreg-master.zip`, so it needs a C++
   compiler) and `cdsapi`. Making forecasts doesn't need them. For the compiler: macOS
   `xcode-select --install`; Ubuntu/Debian `sudo apt install -y build-essential`; Windows the
   *Desktop development with C++* workload of
   [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/).

7. **Check it works:**
   ```bash
   python -c "import tensorflow as tf; print('OK', tf.__version__)"
   ```

> Prefer conda? Create an environment with Python 3.11 (`conda create -n cgan python=3.11`),
> activate it, and run `pip install -e .` in the project folder.

### Make forecasts

**Catch up on recent days (recommended):**

```bash
python auto_forecasts.py
```

This makes every forecast missing from the last 2 days, for every dataset (IMERG, RFE,
CHIRPS), both accumulations (6h and 24h) and all start times, plus the
[weekly (S2S) forecast](#weekly-s2s-forecasts), then stops. Forecasts that
already exist are skipped, so running it again is safe. The forecasts are made one after
another, so the first full run can take several hours. To make fewer, pick an accumulation,
a dataset, or both:

```bash
python auto_forecasts.py --accumulation 24h                     # IMERG, RFE and CHIRPS, daily
python auto_forecasts.py --accumulation 6h                      # IMERG 6-hourly (the only 6h dataset)
python auto_forecasts.py --dataset imerg                        # IMERG, 6h and 24h
python auto_forecasts.py --dataset rfe                          # RFE (daily only)
python auto_forecasts.py --dataset chirps                       # CHIRPS (daily only)
python auto_forecasts.py --dataset s2s                          # weekly (7d) forecast only
python auto_forecasts.py --time 1200                            # only the 12:00 start time (6h)
```

To choose the days, add `--days_to_check` or a date range to any of the commands above:

```bash
python auto_forecasts.py --days_to_check 7                                      # last 7 days
python auto_forecasts.py --accumulation 24h --start_date 20261020 --final_date 20261025
```

To make a smaller ensemble, e.g. for a quick test run, add `--ensemble_members`:

```bash
python auto_forecasts.py --dataset imerg --accumulation 6h --ensemble_members 50
```

| Option | What it does | If left out |
|--------|--------------|-------------|
| `--dataset imerg`, `rfe`, `chirps` or `s2s` | Which dataset to make forecasts for (`s2s` is the weekly forecast) | All four |
| `--accumulation 6h`, `24h` or `7d` | 6-hourly, daily or weekly rain (`7d` only with `s2s`) | Every accumulation the dataset supports |
| `--time 0000`, `0600`, `1200` or `1800` | Start time (24h forecasts only start at `0000`) | All start times |
| `--days_to_check N` | Look back *N* days from today | 2 |
| `--start_date` / `--final_date YYYYMMDD` | A date range instead | The last `--days_to_check` days |
| `--ensemble_members N` | How many versions of each forecast the model makes (the ensemble size). Fewer is faster and uses less memory, but the probabilities are coarser. Not used by `s2s` | 1000 |

Daily (24h) forecasts also include the regional ELR forecasts for Kenya, Ethiopia, Rwanda
and Uganda (see [The regional (ELR) page](#the-regional-elr-page)). These add about 35 minutes per day
and dataset, but the forecast appears on the website before they start: as soon as all of a
forecast's histograms exist it is listed, then ELR runs, then the raw forecasts are deleted.
If ELR (or one lead) fails, the rest still runs; the raw forecasts are kept, the run ends with
an error, and the next run redoes only what is missing.

**One single forecast:**

```bash
python run_forecast.py --accumulation 24h --date 20261029
CGAN_DATASET=rfe python run_forecast.py --date 20261029           # another dataset
```

| Option | What it does |
|--------|--------------|
| `--date YYYYMMDD` | The day the forecast starts (default: yesterday) |
| `--accumulation 6h`, `24h` or `7d` | 6-hourly or daily rain, or `7d` for the weekly (S2S) forecast in `s2s_forecasts/` |
| `--time 1200` | Start time, for 6h forecasts (`0000`, `0600`, `1200`, `1800`) |
| `--delete_forecasts Y` | Delete the large raw files afterwards and keep only what the maps need |
| `--disable_ELR` | Skip the extra regional (ELR) forecasts |
| `--ELR_country Kenya Uganda` | Make ELR forecasts only for these countries (default: Kenya, Ethiopia, Rwanda and Uganda) |

See `python run_forecast.py --help` for all options.

**Keep forecasting automatically** (this is what the Docker services run):

```bash
python start_forecasting.py                      # IMERG (6h and 24h) and the weekly forecast
CGAN_DATASET=rfe python start_forecasting.py     # RFE
```

It checks every 15 minutes and makes any missing forecasts, until you stop it with `Ctrl + C`.

**What happens during a forecast.** Each output line starts with the dataset name, e.g.
`[IMERG]` or `[RFE]`. A forecast:

1. Downloads the input weather forecast (IFS), if it isn't saved yet, trying three mirror
   websites in turn. New forecasts are published about 8–10 hours after their start time,
   so very recent dates are skipped until then.
2. For RFE and CHIRPS only: downloads the dataset's climatology file
   (`RFE_climatology_meansd_doy.nc` or `CHIRPS_climatology_meansd_doy.nc`, 200–250 MB) into
   `datasets/<dataset>/climatology/` from the
   [ICPAC data portal](https://icpac-data-portal-8979869085.europe-west1.run.app/cgan-data/climatology-datasets/),
   if it isn't there yet. This happens once. An interrupted download carries on where it
   stopped the next time. If it can't be downloaded, the forecast is still made, but
   without climatology and less accurately (the log says `WARNING: could not download`).
3. Runs the model to produce 1000 possible versions of the forecast (an "ensemble"). This
   is the slow part, and it needs a lot of memory. `auto_forecasts.py --ensemble_members N`
   changes the number.
4. Turns the result into map data for the website, and updates the list of available dates.

A forecast that was interrupted (for example, the computer ran out of memory) is detected
and made again on the next run.

### Weekly (S2S) forecasts

The weekly forecast gives the chance of different amounts of rain over a **whole week**, for
**1, 2 and 3 weeks ahead**. It covers the Admin 1 regions of **Kenya, Ethiopia, Rwanda and
Uganda** (one value per region, not a map of pixels). It is quite different from the daily
forecasts:

- The input is ECMWF's extended-range (sub-seasonal, "S2S") forecast, already processed by
  the University of Oxford, not the IFS forecast the cGAN uses.
- It is calibrated with **IDR** (isotonic distributional regression) models trained against
  IMERG. There is no cGAN and no TensorFlow, so it needs only about 2 GB of memory and a few
  minutes per day.
- It doesn't depend on `CGAN_DATASET`: there is one weekly forecast, shown with the IMERG data.

**Make the weekly forecasts for recent days (recommended):**

```bash
python auto_forecasts.py --dataset s2s                                           # last 2 days
python auto_forecasts.py --dataset s2s --days_to_check 7                         # last 7 days
python auto_forecasts.py --dataset s2s --start_date 20261101 --final_date 20261107
```

**One date:**

```bash
python run_forecast.py --accumulation 7d --date 20261124 --delete_forecasts Y
```

| Option | What it does |
|--------|--------------|
| `--accumulation 7d` | Make the weekly forecast (instead of the cGAN 6h/24h forecast) |
| `--date YYYYMMDD` | The day the forecast starts (default: yesterday). Only `0000` start times exist. |
| `--delete_forecasts Y` | Delete the downloaded input and intermediate files afterwards, keeping only what the website needs |

`CGAN_DATASET`, `--time` and the ELR options are ignored for `7d`.

**What happens during a weekly forecast.** The runner's own lines start with `[S2S]`. For
each date it:

1. Skips the date if its three histograms (one per lead week) already exist.
2. Downloads the processed S2S input for that date (three small NetCDF files) from Oxford.
   The input is published about **12 hours** after the start time; until then the run stops
   with `S2S input data for <date> is not available yet; try again later` and the next run
   tries again.
3. Averages the forecast over each region (using `s2s_forecasts/regionmasks/`).
4. The first time only: downloads the IDR models (`idr_models.zip`, about 540 MB, unzipped to
   about 8.7 GB) from Oxford, or else from the
   [ICPAC data portal](https://icpac-data-portal-8979869085.europe-west1.run.app/cgan-data/climatology-datasets/).
   An interrupted download carries on where it stopped the next time. To skip the download,
   unzip a copy of `idr_models.zip` into `store/forecasts/s2s/idr_models/` yourself.
5. Runs the IDR models and saves one histogram per region and lead week, then updates the
   list of available dates for the website.

Where its files go (inside the [store](#where-your-data-is-saved)):

| Folder | Contents |
|--------|----------|
| `forecasts/s2s/s2s_data/` | Downloaded and intermediate input (`raw/`, `processed/`, `regional_means/`) |
| `forecasts/s2s/idr_models/` | The IDR models (~8.7 GB, downloaded once) |
| `interface/imerg/counts_s2s/<year>/` | The forecasts the website shows: `<YYYY-MM-DD>_histogram_<regionmask>_<N>wklead.nc`, plus `available_dates.json` and `region_config.json` |

Every way of running it uses these same folders: local runs (`run_forecast.py`,
`auto_forecasts.py`, or `s2s_forecasts/run_s2s_forecast.py` on its own) write straight to the
store, and the Docker `imerg` service and the Cloud Run job `cgan-jobs-s2s-7d` mount the
same store folders (or bucket folders) into the container. `s2s_forecasts/s2s_paths.py`
decides the paths; set `CGAN_S2S_WORK_DIR` or `CGAN_S2S_COUNTS_DIR` only to override them.

To view them, open the forecast page and set **Accumulation Period** to **Weekly (7-day)**
(see [Weekly forecasts on the forecast page](#weekly-forecasts-on-the-forecast-page)), or,
with `python -m http.server`, click **7 day accumulations** on the start page.

**Retraining the IDR models** is only needed by the model developers. It uses
`s2s_forecasts/train_and_save_idr_models.py` and the `idr_*_from_regionmask.py` scripts,
which need the extra packages from `uv sync --extra s2s-training` (see step 6 of
[Install](#install)) and a [Copernicus CDS](https://cds.climate.copernicus.eu/) account for
`cdsapi`.

### View the forecasts

There are two ways to view forecasts. Both read from your
[store](#where-your-data-is-saved) and show IMERG, RFE and CHIRPS.

**Option 1: the full website (`fastapi dev`).** This is the same website used in
production:

```bash
fastapi dev
```

Open **http://localhost:8000** and click through to the forecasts (or go straight to
http://localhost:8000/showForecasts.html).

- `fastapi dev` restarts itself when you change the code. For a server that stays up, use
  `fastapi run --port 8000` instead.
- If your store isn't the default `./store` folder, give the server the same setting:
  `STORE=/mnt/data/cgan fastapi dev`.

**Option 2: a simple file viewer (`python -m http.server`).** This needs nothing beyond
Python, so it's handy for a quick look:

```bash
python -m http.server 8000
```

Open **http://localhost:8000** and click **View forecasts** (or **7 day accumulations** for
the [weekly forecasts](#weekly-s2s-forecasts)). The same page also links to the raw data
folders.

- This viewer always reads the `store` folder inside the project. If your data is
  somewhere else, link it once: `ln -s /mnt/data/cgan store` (macOS/Linux).
- Both options use port 8000, so run only one at a time, or give one another port
  (e.g. `python -m http.server 8080`).

---

## Using the forecast page

Open the forecast page:

| Setup | Address |
|-------|---------|
| Docker | http://localhost/showForecasts.html |
| `fastapi dev` | http://localhost:8000/showForecasts.html |
| `python -m http.server` | http://localhost:8000, then **View forecasts** |

> Remember that these are **experimental** forecasts (see the note at the top of this page).

### Your first map in four steps

1. **Pick the forecast.** Set **Accumulation Period** to *24-hour* (rain per day; the easiest
   to start with) and **Reference Dataset** to *IMERG*, *RFE* or *CHIRPS*.
2. **Pick the date.** Under **Initialization Date & Time**, choose the day the forecast
   starts. **Valid Time** picks which day (or 6-hour period) of that forecast to show.
3. **Pick the area.** Choose your country under **Region**, or keep *East Africa*. An
   **Admin 1** menu then appears so you can zoom to a province, region, county or district,
   and its outline is drawn on the map.
4. **Read the map.** By default, the colours show the **chance of rain above an amount**
   (the *Value Threshold*). Tick **Show plot explanation** below the maps for a
   plain-language description of what you're looking at.

**Tip:** click anywhere on the map to see a chart (a *histogram*) of all the rainfall
amounts the model thinks are possible at that spot. Use the arrow keys to move the point
around, and **Remove histograms** to hide the charts.

### Which plot type should I use?

| Plot Type | Answers the question | Good for |
|-----------|----------------------|----------|
| **Probability to exceed value** (default) | "How likely is more than *X* mm of rain?" Set *X* in **Value Threshold**. | Most users; e.g. the chance of heavy rain above 20 mm/day |
| **Values below probability** | "How much rain could fall?" Set the **Probability Threshold**: *50%* gives a typical amount, *95%* a high amount that only 5% of the forecasts go above. | Planning for a likely or worst-case amount |
| **Ensemble mean** | The average of all forecast versions | Technical users. It can mislead for rainfall; *Values below probability* at 50% is usually better. |
| **Ensemble standard deviation** | How much the forecast versions disagree | Technical users. *Values below probability* at 95% is usually a clearer guide. |

### All the controls

| Control | What it does |
|---------|--------------|
| **Accumulation Period** | Rain per 6 hours or per day. RFE and CHIRPS are daily only; picking one switches to 24-hour. |
| **Forecast Model** | The input weather forecast. This project makes forecasts from **ECMWF IFS**, so leave it on that. |
| **Reference Dataset** | Which rainfall observations the model learned from (IMERG, RFE or CHIRPS) |
| **Region** / **Admin 1** | The area shown on the map |
| **Initialization Date & Time** | When the forecast started (UTC). Only dates that have forecasts are listed. |
| **Valid Time** | Which part of the forecast to show, or all of them side by side |
| **Style** | Colour scheme, including those used by ICPAC, the Kenya Meteorological Department (KMD), the Ethiopian Meteorological Institute (EMI) and ECMWF |
| **Plot Type** | What the colours mean (see the table above) |
| **Value Threshold** / **Units** | The rainfall amount used by *Probability to exceed value*, in mm/h, mm/6h or mm/day |
| **Probability Threshold** | The percentage used by *Values below probability* |
| **Display Format** | Show chances as percentages or as words ("Very low", "Low", "Medium", "High") |

### Weekly forecasts on the forecast page

Set **Accumulation Period** to **Weekly (7-day)**. The map controls are replaced by:

| Control | What it does |
|---------|--------------|
| **Region** | The Admin 1 region (Kenya, Ethiopia, Rwanda or Uganda) to show |
| **Initialization Date** | The day the forecast started. Only dates that have weekly forecasts are listed. |
| **Week Starting** | Which week to show: 1, 2 or 3 weeks ahead |
| **Value Threshold** / **Probability Threshold** | As for the daily forecasts: the chance of more than a given amount of rain in the week, or the amount exceeded with a given chance |

The chart shows how likely each amount of weekly rain is in that region, and a map below it
shows the regions the weekly forecast covers. With `python -m http.server`, the
**7 day accumulations** page on the start page shows the same forecasts, read from
`store/interface/imerg/counts_s2s/`. If no dates are listed, no weekly forecasts
have been made yet (see [Weekly (S2S) forecasts](#weekly-s2s-forecasts)).

### The regional (ELR) page

The **Ensemble logistic regression** page shows the chance of daily rain above 20, 30 or 40 mm
in **Kenya, Ethiopia, Rwanda and Uganda**, worked out separately for each county or district
(for Uganda, for each of six rainfall regions).
Open it at http://localhost/ensemble_logistic_regression.html (Docker),
http://localhost:8000/ensemble_logistic_regression.html (`fastapi dev`), or from the
**Ensemble logistic regression** link on the `python -m http.server` start page.

Pick the **Reference Dataset** (IMERG, RFE or CHIRPS), the country, the date and the
threshold; the map title names the model and dataset, e.g. *IFS+cGAN-RFE+ELR forecast*.
If it says no forecasts are available, none have been made yet for that dataset: ELR
forecasts are only made with daily (24h) forecasts.

### For technical users

- Each forecast is an ensemble of **1000 members** by default (`ensemble_members` in the
  forecast yaml configs; `auto_forecasts.py --ensemble_members N` overrides it through the
  `CGAN_ENSEMBLE_MEMBERS` environment variable). The page doesn't load them directly.
  It reads per-pixel **histogram counts** (`counts_<YYYYMMDD>_<HH>_<lead>h.nc`) and the list
  of available dates (`available_dates.json`) from the store's `interface/<dataset>/IFS_cGAN_counts_6h`
  and `IFS_cGAN_counts_24h` folders.
- The website serves these under `/data/` (IMERG) and `/data/rfe/`, `/data/chirps/`. The
  simple file viewer reads `/store/interface/<dataset>/` directly.
- The page's code is in `interface/static/js/` (website) and `interface/view_forecasts/`
  (file viewer). The two copies of `testScript.js` are **not** identical: the file viewer's
  also shows raw IFS variables (the *Post-processing* menu), and the website's adds the
  weekly view (`weeklyForecasts.js`). Shared fixes, such as data paths, need making in both.
  The weekly forecasts likewise have one script per page: `interface/static/js/weeklyForecasts.js`
  (website) and `interface/view_forecasts/js/S2S.js` (file viewer); keep their data-folder
  rule the same.
- Map outlines are in `interface/static/boundaries/` (copied to
  `interface/view_forecasts/boundaries/`). Each country has a `<Country>_border.json` and one
  `<Region>_boundary.json` per Admin 1 unit. `regional_names.json` lists which files to load
  and `region_bboxes.json` fills the **Admin 1** menu; the names in both must match.

  | Country | Admin 1 units | Source |
  |---------|---------------|--------|
  | Burundi | 18 provinces | `shapes/Burundi_shapes` |
  | Djibouti | 6 regions | `shapes/Djibouti_shapes` |
  | Eritrea | 6 regions | `shapes/Eritrea_shapes` (names from ISO codes) |
  | Ethiopia | 13 regions | OCHA COD-AB 2021 (`shapes/Ethiopia_shapes`) |
  | Kenya | 47 counties | `shapes/Kenya_shapes` |
  | Rwanda | 5 provinces | `shapes/Rwanda_shapes` |
  | Somalia | 18 regions | geoBoundaries / OpenStreetMap, ODbL 1.0 (`shapes/Somalia_shapes`) |
  | South Sudan | 10 states | `shapes/South Sudan_shapes` |
  | Sudan | 18 states | `shapes/Sudan_shapes` |
  | Tanzania | 30 regions | `shapes/Tanzania_shapes` |
  | Uganda | 111 districts | `shapes/Uganda_shapes` |

- To rebuild the Somalia, Uganda, Eritrea and Ethiopia outlines from `shapes/`, then shrink
  all outline files for fast loading, run:

  ```bash
  python shapes/build_admin1_boundaries.py
  python shapes/simplify_boundaries.py
  rsync -a --delete interface/static/boundaries/ interface/view_forecasts/boundaries/
  ```

If the page says **"No ... forecasts available"**, no forecast has been made yet for that
dataset, accumulation and date. See [Troubleshooting](#troubleshooting).

---

## Where your data is saved

Everything (downloaded input, forecasts and the website's map data) goes into **one
folder, the store**. By default that's `store/` inside the project.

To use another location, such as a bigger disk:

- **With Docker:** set `STORE=/path/to/folder` in `.env`.
- **With Python:** run `export STORE=/path/to/folder` (macOS/Linux) in the terminal before
  your commands.

Inside the store:

```
store/
├── forecasts/
│   ├── IFS_6h_forecast_data/       # downloaded input (shared by all datasets)
│   ├── IFS_24h_forecast_data/
│   ├── imerg/6h/cGAN_forecasts/    # raw model output, per dataset
│   ├── imerg/24h/cGAN_forecasts/
│   ├── rfe/24h/cGAN_forecasts/
│   ├── chirps/24h/cGAN_forecasts/
│   └── s2s/                        # weekly (7d) input data and IDR models (~8.7 GB)
└── interface/
    ├── imerg/                      # what the website shows, per dataset (weekly: counts_s2s/)
    ├── rfe/
    └── chirps/
```

Docker and the Python setup use the same layout, so you can switch between them without
moving data.

---

## Asking the web server to make a forecast

While the full website is running, you can start a forecast from your browser:

1. Open http://localhost:8000/docs (with Docker: http://localhost/docs)
2. Click **/gen-forecast**, then **Try it out**
3. Fill in the date and options (or leave them empty for today), then click **Execute**

Or from the terminal:

```bash
curl "http://localhost:8000/gen-forecast?accumulation=24h&forecast_date=20261029"
```

| Parameter | Values | Default |
|-----------|--------|---------|
| `accumulation` | `6h`, `24h` | the dataset's default |
| `forecast_date` | `YYYYMMDD` | today |
| `time` | `0000`, `0600`, `1200`, `1800` | `0000` |
| `delete_forecasts` | `Y`, `N` | `Y` |

The reply `{"status": "started"}` means the forecast has started. It finishes in the
background a few minutes later; watch the server's terminal (or `docker compose logs -f web`)
for progress. The server makes forecasts for the dataset it was started with
(`CGAN_DATASET`, default `imerg`).

---

## Updating to a newer version

```bash
git pull
uv sync                                          # if you run the project directly
docker compose up -d --build --remove-orphans    # if you use Docker
```

Always run `uv sync` (or rebuild Docker) after updating: some packages are fixed at exact
versions (see [Troubleshooting](#troubleshooting)), and the project won't work correctly
with others.

Your forecasts are in the store, so they're kept. If you downloaded a ZIP instead, download
the new one and copy your old `store` folder into it (or set `STORE` to the same place).

**Forecasts made before November 2026** are in folders called `counts_6h`/`counts_24h`;
they are now called `IFS_cGAN_counts_6h`/`IFS_cGAN_counts_24h`. Nothing to do: before each
forecast, `run_forecast.py` moves its own dataset's old folder to the new name, then carries
on, so the first run after updating migrates the store. To migrate everything at once instead
(or to preview it, or keep the old names as links for other sites reading the data), stop the
forecast services and run:

```bash
python rename_counts_folders.py --dry-run   # see what will be moved
python rename_counts_folders.py --link      # move them; --link keeps the old names as links
```

On Google Cloud the jobs migrate the bucket the same way; `--gcs <bucket>` does it from
outside (see `python rename_counts_folders.py --help`).

---

## Troubleshooting

**Docker: the forecast service keeps restarting**
It is running out of memory. Give Docker more memory (macOS: Docker Desktop
**Settings → Resources**; Windows: `.wslconfig`, see [Install Docker](#windows-10--11);
Linux: `CGAN_MEM_LIMIT` in `.env`), and run only one forecast service
(`docker compose up -d web imerg nginx`).

**Docker: "Cannot connect to the Docker daemon" or "error during connect"**
Docker isn't running. Start Docker Desktop (Windows / macOS) and wait until it is ready, or
on Linux run `sudo systemctl start docker`.

**Docker on Linux: "permission denied while trying to connect to the Docker daemon socket"**
Your user isn't in the `docker` group yet. Run `sudo usermod -aG docker $USER`, then log
out and back in.

**`docker: 'compose' is not a docker command`** (or `unknown command: docker compose`)
The Compose plugin is missing, usually because Docker came from the distribution's old
`docker.io` package. Reinstall Docker from Docker's packages (see [Linux](#linux)), or on
Ubuntu / Debian with Docker's repository set up, run `sudo apt install docker-compose-plugin`.

**Windows: "WSL 2 installation is incomplete" or Docker Desktop won't start**
Run `wsl --update` in PowerShell as administrator, restart the computer, and check that
virtualisation is turned on in the BIOS/UEFI (see [Windows 10 / 11](#windows-10--11)).

**"command not found" for `uv`, `python` or `fastapi`**
Close and reopen the terminal, go to the project folder, and activate the environment
again (see step 5 of [Install](#install)).

**`No module named 'tensorflow'` (or any other module)**
The environment isn't active. Activate it (`source .venv/bin/activate` on macOS / Linux,
`.venv\Scripts\Activate.ps1` in Windows PowerShell; see [Install](#install)), and run `uv sync`
if it still fails.

**`uv sync` says a package "doesn't have a wheel for the current platform"**
TensorFlow 2.15 only runs on Python 3.11 on Windows (64-bit Intel/AMD), Linux (x86_64 or
ARM64) and macOS (Intel or Apple Silicon). Windows on ARM is not supported. Check with
`python --version` that the environment uses Python 3.11; if not, recreate it with
`uv venv --python 3.11 --clear`, activate it, and run `uv sync` again.

**"is not available from any known source"**
The input weather forecast for that date isn't published yet (it takes about 8–10 hours),
or the computer can't reach the internet. Try an earlier date, or try again later.

**"S2S input data for ... is not available yet; try again later"**
The weekly forecast's input for that date isn't published yet (it takes about 12 hours after
the start time). Nothing is wrong: the next run (or the Docker service, 15 minutes later)
tries again. If it persists for older dates, check the computer can reach
https://rain.physics.ox.ac.uk.

**"Could not download the IDR models"**
Neither Oxford nor the ICPAC data portal could be reached for the weekly forecast's models.
Run again later (a partial download is kept and resumed), or download `idr_models.zip` from
one of the addresses in `s2s_forecasts/get_idr_models.py` and unzip it into
`store/forecasts/s2s/idr_models/`.

**`git: command not found`** (or "'git' is not recognized" on Windows)
Git isn't installed, or the terminal was opened before it was. See
[Install Git](#install-git), then close and reopen the terminal.

**The forecast stops with "Killed" or exit code 137**
The computer ran out of memory. Close other programs, make one forecast at a time, or use
a machine with more RAM.

**The website shows no forecasts**
- Check that forecasts exist: `ls store/interface/imerg/IFS_cGAN_counts_24h` (or `rfe`, `chirps`).
  If it's empty, make some forecasts ([Docker](#easy-setup-with-docker) or [Python](#make-forecasts)).
- Check the website is reading the right store (see the `STORE` notes in
  [View the forecasts](#view-the-forecasts)).
- Try a different date, accumulation or dataset on the forecast page.
- Reload the page with `Ctrl + Shift + R` to bypass old cached files.

**The Admin 1 menu lists regions but no outlines are drawn**
- Check you're running the server from an up-to-date copy of the project
  (`git pull`; run `pwd` in the server's terminal to see which folder it is).
- Maps (and so outlines) only appear when forecasts exist; see
  [The website shows no forecasts](#troubleshooting) above.
- With `python -m http.server`, reload with `Ctrl + Shift + R` (`Cmd + Shift + R` on a
  Mac) after updating, as that server lets the browser keep old files.

**"Address already in use" / port 8000 is busy**
Another server is already running on that port. Stop it with `Ctrl + C` in its terminal, or
use another port: `fastapi dev --port 8001` or `python -m http.server 8001`.

**"another ... run is in progress ... skipping"**
`auto_forecasts.py` won't make the same dataset and accumulation twice at the same time. It
skips that one and carries on with the others; the run already in progress covers it.

**ELR fails with `'SplineTransformer' object has no attribute 'handle_missing'` or a
`BSpline` error**
The regional (ELR) models only load with the package versions they were saved with
(scikit-learn 1.5.2 and SciPy 1.14.1, fixed in `pyproject.toml`). Run `uv sync`, or rebuild
Docker, then run `auto_forecasts.py` again to make the missing ELR forecasts.

**ELR fails with "Too many open files"**
Fixed in the current version: update the code (see
[Updating to a newer version](#updating-to-a-newer-version)). On an older copy, raise the
limit first with `ulimit -n 4096` in the same terminal.

Still stuck? Open an issue at https://github.com/icpac-igad/SEWAA-forecasts/issues and
include the error message.

---

## What's in this folder

```
SEWAA-forecasts/
├── auto_forecasts.py        # Make missing forecasts for a range of days, then stop
├── run_forecast.py          # Make one forecast
├── start_forecasting.py     # Keep making forecasts automatically
├── main.py                  # The website (FastAPI)
├── index.html               # Home page for `python -m http.server`
├── dataset_config.py        # Settings for each dataset (IMERG, CHIRPS, RFE)
├── job_lock.py              # Stops two identical runs at once
├── 6h_accumulations/        # 6-hour model and scripts
├── 24h_accumulations/       # 24-hour model and scripts
├── datasets/
│   ├── shared/              # Files every dataset uses (elevation, land-sea mask)
│   └── imerg/, rfe/, chirps/   # Each dataset's models and settings; rfe and chirps also
│                            #   have climatology/ (long-term rainfall averages, not in git;
│                            #   downloaded on the first forecast)
├── ELR/                     # Regional forecasts for Kenya, Ethiopia, Rwanda and Uganda
├── s2s_forecasts/           # Weekly (S2S) forecasts: `run_forecast.py --accumulation 7d`
│                            #   (see "Weekly (S2S) forecasts")
├── interface/               # Website pages, scripts and map boundaries
├── shapes/                  # Country and county boundaries
├── store/                   # Your data (see "Where your data is saved")
├── configs/                 # Web server (nginx) settings for Docker
├── deploy/                  # Google Cloud deployment
├── Dockerfile, nginx.Dockerfile, docker-compose.yml, .env.example   # Docker setup
├── cloudbuild.yaml          # Google Cloud build
└── pyproject.toml, uv.lock  # Python packages
```

---

## More information

- The cGAN method: Harris et al. (2022), *A generative deep learning approach to stochastic
  downscaling of precipitation forecasts*, https://doi.org/10.1029/2022MS003120
- ECMWF IFS forecasts: https://www.ecmwf.int/
- Rainfall datasets: [IMERG](https://gpm.nasa.gov/data/imerg),
  [CHIRPS](https://www.chc.ucsb.edu/data/chirps),
  [RFE](https://www.cpc.ncep.noaa.gov/products/international/data.shtml)
- ICPAC forecasts website: https://cgan.icpac.net/

Maintained by ICPAC-IGAD. The models are experimental research models; see the note at the
top of this page.
