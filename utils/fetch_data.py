"""Download the app's data from its separate GitHub repository on first start.

The data (./data and ./litcovid) lives in its own repo so this app repo stays small.
On a fresh server (e.g. after a Streamlit Cloud reboot) it is downloaded once;
afterwards the local copy is reused.

Set the DATA_REPO environment variable (or Streamlit secret) to point elsewhere.
"""
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_DATA_REPO = "osmanbeyoglulab/covid_website_data"
BRANCH = "main"
FOLDERS = ["data", "litcovid"]
SPARSE = ["data/data", "data/drugs", "data/hTFtarget", "data/umaps", "litcovid"]
MARKER = Path(".data_ready")


def _repo():
    repo = os.environ.get("DATA_REPO")
    if not repo:
        try:
            import streamlit as st
            repo = st.secrets.get("DATA_REPO")
        except Exception:
            repo = None
    return repo or DEFAULT_DATA_REPO


def _download(repo, dest):
    """Shallow git clone if git is available, otherwise download the zip archive."""
    if repo.startswith(("/", ".")) and "://" not in repo:   # local folder, used for testing
        shutil.copytree(repo, dest, dirs_exist_ok=True)
        return
    url = repo if "://" in repo else f"https://github.com/{repo}.git"
    if shutil.which("git"):
        # Shallow, sparse clone: fetch only the folders the app reads (skips data/my_data)
        run = lambda *a: subprocess.run(["git", *a], check=True, capture_output=True, cwd=dest)
        run("clone", "--depth", "1", "--branch", BRANCH, "--filter=blob:none", "--sparse", url, ".")
        run("sparse-checkout", "set", *SPARSE)
        return
    zip_url = f"https://codeload.github.com/{repo}/zip/refs/heads/{BRANCH}"
    zip_path = Path(dest) / "_data.zip"
    with urllib.request.urlopen(zip_url) as r, open(zip_path, "wb") as f:
        shutil.copyfileobj(r, f)                 # stream to disk, not memory
    with zipfile.ZipFile(zip_path) as z:
        members = [m for m in z.namelist() if any(f"/{s}/" in m for s in SPARSE)]
        z.extractall(dest, members)
    zip_path.unlink()
    inner = next(p for p in Path(dest).iterdir() if p.is_dir())   # <repo>-<branch>/
    for item in inner.iterdir():
        shutil.move(str(item), dest)


def ensure_data():
    """Make sure ./data and ./litcovid exist. Returns quickly once they do."""
    if MARKER.exists() and all(Path(f).exists() for f in FOLDERS):
        return
    repo = _repo()
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        _download(repo, tmp)
        for f in FOLDERS:
            src = Path(tmp) / f
            if not src.exists():
                raise RuntimeError(f"Data repo {repo} has no '{f}' folder")
            if Path(f).exists():
                shutil.rmtree(f)
            shutil.move(str(src), f)
    MARKER.write_text(repo)
