#!/usr/bin/env python
"""Rename existing histogram-counts folders to the IFS_cGAN_counts_* naming.

The interface data used to live in counts_6h/ and counts_24h/; forecasts now write to
IFS_cGAN_counts_6h/ and IFS_cGAN_counts_24h/ (the upstream SEWAA-forecasts names, which
leave room for raw IFS_counts_* alongside). This moves products made before the rename so
the website keeps showing them.

run_forecast.py does this automatically for its own dataset and accumulation before every
forecast, so the forecast jobs migrate a store on their first run after updating. Run it by
hand to migrate everything at once, to preview (--dry-run), to leave compatibility links
(--link), or for the Cloud Storage bucket from outside Cloud Run (--gcs). Stop the forecast
jobs first, so nothing writes into a folder while it is being moved.

Local folders checked (each holding counts_6h/ and/or counts_24h/):
    ${STORE:-./store}/interface/<imerg|rfe|chirps>   (the default store layout)
    ./interface/data                                (the CGAN_DATA_MOUNTED / in-repo layout)
    any extra folders given on the command line

    python rename_counts_folders.py --dry-run          # show what would happen
    python rename_counts_folders.py                    # rename
    python rename_counts_folders.py --link             # rename, leave counts_* -> IFS_cGAN_counts_* symlinks
    python rename_counts_folders.py /mnt/data/interface/imerg
    python rename_counts_folders.py --gcs my-forecast-bucket --dry-run   # Cloud Run bucket

If a folder already has both names (e.g. a forecast ran after updating the code), the old
folder's files are merged into the new one; files present in both are left in the old
folder and reported, and that folder's available_dates.json is rebuilt.
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(ROOT, os.path.expanduser(os.path.expandvars(os.environ.get("STORE", "store"))))
DATASETS = ("imerg", "rfe", "chirps")
ACCUMULATIONS = (6, 24)


def old_name(accum):
    return f"counts_{accum}h"


def new_name(accum):
    return f"IFS_cGAN_counts_{accum}h"


def default_roots():
    roots = [os.path.join(STORE, "interface", d) for d in DATASETS]
    roots.append(os.path.join(ROOT, "interface", "data"))
    return roots


def merge_tree(src, dst, dry_run):
    """Move every file under src into dst unless dst already has it. Returns the clashes."""
    clashes = []
    # Merging into an existing folder: its available_dates.json is rebuilt from the merged
    # files afterwards. Moving into a new one: the old list is still right, so it moves too.
    dst_existed = os.path.exists(dst)
    for dirpath, _, filenames in os.walk(src):
        rel = os.path.relpath(dirpath, src)
        target_dir = os.path.normpath(os.path.join(dst, rel))
        for fname in filenames:
            if rel == "." and fname == "available_dates.json" and dst_existed:
                continue
            s, d = os.path.join(dirpath, fname), os.path.join(target_dir, fname)
            if os.path.exists(d):
                clashes.append(s)
                continue
            if not dry_run:
                os.makedirs(target_dir, exist_ok=True)
                shutil.move(s, d)
    if not dry_run:
        # Drop the directories (and stale available_dates.json) that are now empty
        stale = os.path.join(src, "available_dates.json")
        if not clashes and os.path.isfile(stale):
            os.remove(stale)
        for dirpath, _, _ in sorted(os.walk(src), key=lambda w: -len(w[0])):
            try:
                os.rmdir(dirpath)
            except OSError:
                pass
    return clashes


def rebuild_available_dates(root, accum):
    """Rerun the interface's find_available_dates.py for this folder."""
    run_dir = os.path.join(ROOT, f"{accum}h_accumulations")
    env = dict(os.environ, CGAN_INTERFACE_DATA_DIR=root)
    r = subprocess.run([sys.executable, "find_available_dates.py"], cwd=run_dir, env=env)
    if r.returncode != 0:
        print(f"  WARNING: find_available_dates.py failed (exit {r.returncode}); it is rebuilt "
              f"on the next {accum}h forecast.")


def migrate_counts_folder(root, accum, link=False, dry_run=False, rebuild=True, log=print):
    """Bring root's counts_<accum>h folder into the IFS_cGAN_counts_<accum>h naming.

    Returns the number of files left behind in the old folder because the new one already
    had them (0 when everything was moved, or there was nothing to move). Raises OSError
    if a file can't be moved.
    """
    old, new = os.path.join(root, old_name(accum)), os.path.join(root, new_name(accum))
    if os.path.islink(old):
        log(f"{old} is already a link to the new folder; nothing to rename.")
        return 0
    if not os.path.isdir(old):
        return 0

    merge = os.path.exists(new)
    if not merge:
        log(f"{'Would rename' if dry_run else 'Renaming'} {old} -> {new}")
        if not dry_run:
            try:
                os.rename(old, new)
            except OSError as err:
                # Cloud Storage FUSE mounts (Cloud Run) refuse to rename a non-empty
                # directory; moving the files one by one works there.
                log(f"  directory rename not supported here ({err}); moving files instead.")
                merge = True
    if merge:
        if os.path.exists(new):
            log(f"{'Would merge' if dry_run else 'Merging'} {old} into existing {new}")
        clashes = merge_tree(old, new, dry_run)
        for c in clashes:
            log(f"  kept (already in {new_name(accum)}): {c}")
        if not dry_run and rebuild:
            rebuild_available_dates(root, accum)
        if clashes:
            # The old folder still holds files; don't hide them behind a link
            return len(clashes)

    if link:
        log(f"{'Would link' if dry_run else 'Linking'} {old} -> {new_name(accum)}")
        if not dry_run:
            os.symlink(new_name(accum), old)
    return 0


def migrate_local(root, link, dry_run):
    """Rename root's counts_*h folders. Returns the number of clashing files left behind."""
    return sum(migrate_counts_folder(root, accum, link, dry_run) for accum in ACCUMULATIONS)


def gcloud(*args, dry_run=False, check=True):
    cmd = ["gcloud", "storage", *args]
    if dry_run:
        print("  would run:", " ".join(cmd))
        return None
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def gcs_exists(url):
    r = subprocess.run(["gcloud", "storage", "ls", url], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() != ""


def migrate_gcs(bucket, keep_old, dry_run):
    """Copy interface/<dataset>/counts_*h to IFS_cGAN_counts_*h in the bucket, then delete the old."""
    for dataset in DATASETS:
        for accum in ACCUMULATIONS:
            old = f"gs://{bucket}/interface/{dataset}/{old_name(accum)}"
            new = f"gs://{bucket}/interface/{dataset}/{new_name(accum)}"
            if not gcs_exists(old):
                continue
            print(f"{'Would copy' if dry_run else 'Copying'} {old} -> {new}")
            # rsync without --delete-unmatched-destination-objects: files already in the new
            # folder (newer forecasts) win, nothing in it is removed.
            gcloud("rsync", "--recursive", "--no-clobber", old, new, dry_run=dry_run)
            if keep_old:
                print(f"  keeping {old} (--keep_old)")
            else:
                gcloud("rm", "--recursive", old, dry_run=dry_run)
    print("Rebuild each available_dates.json by running the next forecast job, or locally with "
          "find_available_dates.py against a mounted copy.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("roots", nargs="*",
                        help="Folders holding counts_6h/ or counts_24h/ (default: the store and interface/data)")
    parser.add_argument("--dry-run", action="store_true", help="Only print what would be done")
    parser.add_argument("--link", action="store_true",
                        help="Leave counts_*h as a symlink to the new folder, so old URLs keep working")
    parser.add_argument("--gcs", metavar="BUCKET",
                        help="Migrate the interface/<dataset>/ prefixes of this GCS bucket instead")
    parser.add_argument("--keep_old", action="store_true",
                        help="With --gcs: copy only, keep the old folders (e.g. until cgan-cms reads the new names)")
    args = parser.parse_args()

    if args.gcs:
        migrate_gcs(args.gcs, args.keep_old, args.dry_run)
        sys.exit(0)

    roots = args.roots or default_roots()
    clashes = 0
    for root in roots:
        if os.path.isdir(root):
            clashes += migrate_local(os.path.abspath(root), args.link, args.dry_run)
        elif args.roots:
            print(f"{root} does not exist; skipping.")
    if clashes:
        print(f"{clashes} file(s) existed under both names and were left in the old folder; "
              f"compare and remove them by hand.")
    print("Done." if not args.dry_run else "Dry run: nothing was changed.")
