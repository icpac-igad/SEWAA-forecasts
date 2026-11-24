#imports
import argparse
from datetime import datetime
from pathlib import Path
import os
import sys

# Paths are anchored to this file, not the current working directory.
SCRIPT_DIR = Path(__file__).resolve().parent          # .../s2s_forecasts
PROJECT_ROOT = SCRIPT_DIR.parent                       # .../

# Define directories. run_forecast.py points these at the data store (CGAN_S2S_WORK_DIR holds
# the downloaded/intermediate s2s_data/ and the IDR models, CGAN_S2S_COUNTS_DIR the histograms
# the interface reads); run on its own, everything stays next to this script.
S2S_WORK_DIR = Path(os.environ.get("CGAN_S2S_WORK_DIR", SCRIPT_DIR))
RAW_S2S_DATA_DIR = S2S_WORK_DIR / "s2s_data" / "raw"
PROC_S2S_DATA_DIR = S2S_WORK_DIR / "s2s_data" / "processed"
REG_MEAN_DATA_DIR = S2S_WORK_DIR / "s2s_data" / "regional_means"
SHAPEFILE_DIR = SCRIPT_DIR / "regionmasks"
IDR_MODEL_FOLDER = S2S_WORK_DIR / "idr_models"
FCST_OUT_DIR = Path(os.environ.get("CGAN_S2S_COUNTS_DIR",
                                   PROJECT_ROOT / "interface" / "view_forecasts" / "data" / "counts_s2s"))
# FCST_OUT_DIR = Path("/nf2/web/rain/ICPAC/operational/s2s_forecasts/s2s_counts")  # FOR OXFORD USE


#Global settings
lead_times_weeks = [1,2,3]
data_source = 'Oxford'
# data_source = 'ECMWF' #FOR OXFORD USE
regionmask_name = "admin1_merged_KeEtRwUg_region_masks_1x1_bool.nc"

os.makedirs(RAW_S2S_DATA_DIR, exist_ok=True)
os.makedirs(PROC_S2S_DATA_DIR, exist_ok=True)
os.makedirs(REG_MEAN_DATA_DIR, exist_ok=True)
os.makedirs(FCST_OUT_DIR, exist_ok=True)


def forecast_exists(year, month, day):
    """True if the histograms for every lead week of this date are already in FCST_OUT_DIR."""
    mask = regionmask_name.split(".")[0]
    return all(
        (FCST_OUT_DIR / f"{year}" / f"{year}-{month:02d}-{day:02d}_histogram_{mask}_{lead}wklead.nc").is_file()
        for lead in lead_times_weeks
    )


def parse_args():
    parser = argparse.ArgumentParser(description="Run S2S download, regional means, and forecast pipeline.")
    parser.add_argument(
        "--date",
        required=True,
        help="Run date in YYYYMMDD format, e.g. 20240527",
    )
    parser.add_argument('--delete_forecasts', help='Should forecasts be deleted or not (Y/N)',default=None,type=str)
    return parser.parse_args()

def main():
    #Parse command line arguments
    args = parse_args()
    date_str = args.date

    try:
        date = datetime.strptime(date_str, "%Y%m%d")
        year, month, day = date.year, date.month, date.day
    except ValueError:
        print("Invalid date format. Please use YYYYMMDD.")
        return
    
    # Parse delete_forecasts
    delete_forecasts = False  # Default
    if (args.delete_forecasts is not None):
        
        if ((args.delete_forecasts == "T") or (args.delete_forecasts == "t") or
            (args.delete_forecasts == "Y") or (args.delete_forecasts == "y")):
            delete_forecasts = True

    # Already made (the scheduled jobs re-check recent dates every run): nothing to do
    if forecast_exists(year, month, day):
        print(f"S2S forecast for {date_str} already exists in {FCST_OUT_DIR}/{year}; skipping.")
        return

    from download_s2s_data import download_and_process_s2s_data, check_if_processed_data_exists
    from make_s2s_regional_means import make_regional_means
    from make_s2s_forecast import produce_s2s_idr_forecasts
    from delete_s2s_forecasts import delete_forecast_files

    #Export region name for plotting
    import json

    with open(f"{FCST_OUT_DIR}/region_config.json", "w") as f:
        json.dump({"regionMaskName": regionmask_name.split(".")[0]}, f)

    #Run download script to get S2S data for this date
    download_and_process_s2s_data(
        year,
        month,
        day,
        data_source=data_source,
        lead_times_weeks=lead_times_weeks,
        delete_grib=True,
        RAW_FOLDER=f"{str(RAW_S2S_DATA_DIR)}/{year}",
        PROC_FOLDER=f"{str(PROC_S2S_DATA_DIR)}/{year}",
    )

    # The input is published some hours after initialisation; stop cleanly until it is
    if not check_if_processed_data_exists(year, month, day, lead_times_weeks=lead_times_weeks,
                                          folder_to_check=f"{str(PROC_S2S_DATA_DIR)}/{year}"):
        sys.exit(f"S2S input data for {date_str} is not available yet; try again later.")

    #Make the regional means for this date
    make_regional_means(
        year,
        month,
        day,
        lead_times_weeks=lead_times_weeks,
        IN_FOLDER=f"{str(PROC_S2S_DATA_DIR)}/{year}",
        OUT_FOLDER=f"{str(REG_MEAN_DATA_DIR)}/{year}",
        REGIONMASK_FOLDER=str(SHAPEFILE_DIR),
        regionmask_name=regionmask_name,
        region_subset=None,
    )

    #Run forecast script to make IDR forecast for this date and save histograms
    produce_s2s_idr_forecasts(
        year,
        month,
        day,
        lead_times_weeks=lead_times_weeks,
        bins="default",
        IDR_MODEL_FOLDER=str(IDR_MODEL_FOLDER),
        regionmask_name=regionmask_name,
        REGIONAL_MEAN_FOLDER=f"{str(REG_MEAN_DATA_DIR)}/{year}",
        OUT_FOLDER=f"{str(FCST_OUT_DIR)}/{year}",
    )

    #Delete forecast files if requested
    if delete_forecasts:
        delete_forecast_files(
            year,
            month,
            day,
            lead_times_weeks,
            f"{str(RAW_S2S_DATA_DIR)}/{year}",
            f"{str(PROC_S2S_DATA_DIR)}/{year}",
            f"{str(REG_MEAN_DATA_DIR)}/{year}",
            regionmask_name,
        )

if __name__ == "__main__":
    main()