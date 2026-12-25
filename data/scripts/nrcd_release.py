"""Fetch one complete official release and retain its original bytes."""
import hashlib
import http.client
import json
import logging
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from .utils import require

REPO = "National-Running-Club-Database/national_running_club_database_public_dataset"
API = f"https://api.github.com/repos/{REPO}"
LIMIT = 128 * 1024 * 1024
LICENSE = "https://creativecommons.org/licenses/by/4.0/"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fetch(url, limit, opener=urlopen, sleep=time.sleep):
    """Bounded requests. Honor short Retry-After delays, stop on long waits or denial."""
    request = Request(url, headers={"User-Agent": "RunningData-local-NRCD/1.0"})
    for attempt in range(3):
        delay = 2 ** attempt
        try:
            with opener(request, timeout=45) as response:
                data = response.read(limit + 1)
                require(len(data) <= limit, "Response exceeded the download limit")
                require(data, "Empty GitHub response")
                return data
        except HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                raise
            retry = error.headers.get("Retry-After")
            if retry is not None:
                if not retry.isdecimal() or int(retry) > 60:
                    raise
                delay = max(delay, int(retry))
            elif error.code == 429:
                raise
        except (URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):
            if attempt == 2:
                raise
        logging.warning("Transient download error. Retrying in %s s", delay)
        sleep(delay)


def check_tag(tag):
    require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag), "Unexpected release identifier")
    return tag


def inspect_zip(path: Path):
    with ZipFile(path) as archive:
        files = archive.infolist()
        require(len(files) < 100 and sum(f.file_size for f in files) <= 512 * 1024**2,
                "Unrecognized archive size")
        require(len({i.filename for i in files}) == len(files), "Repeated archive path")
        require(archive.testzip() is None, "Failed ZIP CRC verification")
        sheets = [f.filename for f in files if f.filename.endswith("/DATASHEET.md")]
        require(len(sheets) == 1, "Missing or ambiguous NRCD datasheet")
        datasheet = archive.read(sheets[0]).decode("utf-8")
        require(LICENSE in datasheet and "CC BY 4.0" in datasheet,
                "Check dataset terms before processing this release")
        commit = archive.comment.decode("ascii")
        require(re.fullmatch("[0-9a-f]{40}", commit), "Missing Git commit identifier")
        return commit


def manifest(path, release):
    tag = check_tag(release["tag_name"])
    require(release["zipball_url"] == f"{API}/zipball/{tag}", "Unexpected archive address")
    return {
        "version": tag, "release_id": release["id"], "published_at": release["published_at"],
        "release_url": release["html_url"], "source_url": release["zipball_url"],
        "downloaded_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
        "license": LICENSE, "commit": inspect_zip(path), "sha256": sha256(path),
        "bytes": path.stat().st_size,
    }


def acquire(root, offline=False):
    cache = root / "raw_data/nrcd"
    cache.mkdir(parents=True, exist_ok=True)
    if offline:
        current = root / "metadata/nrcd/summary.json"
        if current.exists():
            tag = check_tag(json.loads(current.read_text())["release"]["version"])
        else:
            available = list(cache.glob("v*/manifest.json"))
            require(len(available) == 1, "No unambiguous local release. Run once online.")
            tag = check_tag(available[0].parent.name)
    else:
        release = json.loads(fetch(f"{API}/releases/latest", 2**20))
        tag = check_tag(release["tag_name"])
        require(not release["draft"] and not release["prerelease"], "Unexpected unpublished tag")
        require(release["zipball_url"] == f"{API}/zipball/{tag}", "Unexpected download URL")
        if not (cache / tag).exists():
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                folder = Path(temp) / tag
                folder.mkdir()
                path = folder / "source.zip"
                logging.info("Downloading the official %s bulk ZIP", tag)
                path.write_bytes(fetch(release["zipball_url"], LIMIT))
                save_json(folder / "manifest.json", manifest(path, release))
                folder.rename(cache / tag)
        else:
            logging.info("Latest release %s is cached. Verifying it locally.", tag)
    path = cache / tag / "source.zip"
    for entry in (path.parent, path, path.parent / "manifest.json"):
        require(not entry.is_symlink(), f"Unexpected release link at {entry}")
    info = json.loads((path.parent / "manifest.json").read_text())
    require(info["version"] == tag and info["sha256"] == sha256(path)
            and info["commit"] == inspect_zip(path), "Cached release failed integrity checks")
    if not offline:
        require(info["release_id"] == release["id"], "Release was replaced under an existing tag")
    return path, info
