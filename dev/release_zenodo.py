###############################################################################
######  Pack the tables and publish them as a new version on Zenodo       ######
###############################################################################
#
# Record: doi:10.5281/zenodo.24829105, the DOI of all versions, which always
# opens the latest one. Each version also gets a DOI of its own.
#
# 1. Packs output/zenodo/dutch-forecast-challenge-pilot.zip: zenodo/README.md,
#    zenodo/LICENSE, the three tables of output/ and ../species_codes.csv, in a
#    folder dutch-forecast-challenge-pilot/. Every file in the zip has the same
#    fixed date, so the same files give the same zip (same MD5).
# 2. Compares it with the zip of the latest version on Zenodo (MD5). If they are
#    the same, there is nothing to upload and the script stops.
# 3. With --upload: makes a new version on Zenodo with this zip as its only file,
#    publication date today, version label --version (default: today) and the
#    description in zenodo/description.html (HTML; keep its numbers in step with
#    zenodo/README.md). The other metadata are those of the latest version
#    (title, authors, licence, ...): change them on Zenodo. The new version stays a
#    draft: check it at the printed link, then click Publish there. With --publish
#    the script publishes it. Publishing gives the version its DOI and cannot be
#    undone. An unpublished new version left by an earlier run is reused.
#
# Login (only for --upload): a Zenodo personal access token (Zenodo → your name
# → Applications → Personal access tokens → New token, scopes deposit:write and
# deposit:actions), either
#   - in the environment variable ZENODO_TOKEN, or
#   - in ~/.netrc:  machine zenodo.org password <token>  (chmod 600 ~/.netrc)
# No credential is printed or stored by this script.
#
# API: Zenodo's InvenioRDM REST API (https://inveniordm.docs.cern.ch/reference/rest_api_index/).
#
# Usage
# -----
#   uv run python release_zenodo.py                      # pack and compare (no login)
#   uv run python release_zenodo.py --upload             # + new version, as a draft
#   uv run python release_zenodo.py --upload --publish   # + publish it
#   uv run python release_zenodo.py --upload --version 2 # version label "2"
#

import argparse
import hashlib
import netrc
import os
import shutil
import zipfile
from datetime import date
from pathlib import Path
from urllib.parse import quote

import requests

from common.paths import ARCHIVE_FILES, ARCHIVE_FOLDER, ARCHIVE_ZIP, ZENODO_DESCRIPTION

ZENODO = "https://zenodo.org"
API = f"{ZENODO}/api"
RECORD = "24829105"  # concept record: all versions (doi:10.5281/zenodo.24829105)
# Zenodo answers plain JSON in its legacy format; this asks for the InvenioRDM format.
RDM_JSON = {"Accept": "application/vnd.inveniordm.v1+json"}
FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # date of every file in the zip (the earliest a zip can hold)


# ---- the zip ----------------------------------------------------------------
def md5sum(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "md5").hexdigest()


def pack_archive(files, target, folder):
    """Zip the files into target, under folder/, all with FIXED_DATE. Returns the MD5 of the zip."""
    missing = [str(p) for p in files if not Path(p).is_file()]
    if missing:
        raise SystemExit(f"missing: {', '.join(missing)} (README.md, 'Build the tables')")
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for p in files:
            info = zipfile.ZipInfo(f"{folder}/{Path(p).name}", date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16  # rw-r--r--
            with open(p, "rb") as src, z.open(info, "w") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    return md5sum(target)


# ---- Zenodo -----------------------------------------------------------------
class TokenAuth(requests.auth.AuthBase):
    """Bearer token, or none. As session.auth it also keeps requests from sending ~/.netrc as basic auth."""

    def __init__(self, token=None):
        self.token = token

    def __call__(self, r):
        if self.token:
            r.headers["Authorization"] = f"Bearer {self.token}"
        return r


def zenodo_token():
    """Token from ZENODO_TOKEN, else from the password of `machine zenodo.org` in ~/.netrc."""
    token = os.environ.get("ZENODO_TOKEN")
    if token:
        return token
    try:
        entry = netrc.netrc().authenticators("zenodo.org")
    except FileNotFoundError:
        entry = None
    except netrc.NetrcParseError as e:
        raise SystemExit(f"~/.netrc: {e.msg}") from None
    if entry and entry[2]:
        return entry[2]
    raise SystemExit("no Zenodo token: set ZENODO_TOKEN or put it in ~/.netrc (see the header of this script)")


def call(session, method, url, what, **kwargs):
    """One API request → its JSON (None if empty). SystemExit with Zenodo's message if it fails."""
    kwargs.setdefault("timeout", 60)
    r = session.request(method, url, **kwargs)
    if not r.ok:
        try:
            body = r.json()
            detail = body.get("message") or body
            if body.get("errors"):
                detail = f"{detail}\n  {body['errors']}"
        except ValueError:
            detail = r.text[:500]
        hint = ("\n  (is the token valid, with scopes deposit:write and deposit:actions?)"
                if r.status_code in (401, 403) else "")
        raise SystemExit(f"Zenodo, {what}: HTTP {r.status_code}: {detail}{hint}")
    return r.json() if r.content else None


def latest_version(session):
    """The latest published version (InvenioRDM JSON) and its files: {name: MD5}."""
    record = call(session, "GET", f"{API}/records/{RECORD}/versions/latest", "latest version", headers=RDM_JSON)
    files = {key: entry["checksum"].removeprefix("md5:") for key, entry in record["files"]["entries"].items()}
    return record, files


def vocabulary_ids(value):
    """Metadata as Zenodo takes them back: a vocabulary entry ({'id': ..., 'title': ...}) becomes {'id': ...}."""
    if isinstance(value, dict):
        return {"id": value["id"]} if "id" in value else {k: vocabulary_ids(v) for k, v in value.items()}
    if isinstance(value, list):
        return [vocabulary_ids(v) for v in value]
    return value


def draft_body(draft, publication_date, version, description):
    """Body of the PUT that saves the draft: its own access, metadata and custom fields, with the new
    publication date, version label and description (HTML); the fields Zenodo computes (links,
    status, ...) are left out."""
    metadata = vocabulary_ids(draft["metadata"])
    metadata["publication_date"] = publication_date
    metadata["version"] = version
    metadata["description"] = description
    return {
        "access": {k: v for k, v in draft["access"].items() if k in ("record", "files", "embargo")},
        "files": {"enabled": True},
        "metadata": metadata,
        "custom_fields": vocabulary_ids(draft.get("custom_fields", {})),
        "pids": {scheme: {"identifier": pid["identifier"], "provider": pid["provider"]}
                 for scheme, pid in draft.get("pids", {}).items() if scheme == "doi"},  # a DOI reserved on Zenodo
    }


def replace_files(session, draft_id, zip_path, md5):
    """Make zip_path the only file of the draft and check that Zenodo has the same MD5."""
    files_url = f"{API}/records/{draft_id}/draft/files"
    for entry in call(session, "GET", files_url, "files of the draft")["entries"]:
        call(session, "DELETE", f"{files_url}/{quote(entry['key'])}", f"delete {entry['key']}")
    key = zip_path.name
    call(session, "POST", files_url, f"add {key}", json=[{"key": key}])
    with open(zip_path, "rb") as f:
        call(session, "PUT", f"{files_url}/{quote(key)}/content", f"upload {key}", data=f,
             headers={"Content-Type": "application/octet-stream"}, timeout=600)
    entry = call(session, "POST", f"{files_url}/{quote(key)}/commit", f"commit {key}")
    if entry.get("checksum") != f"md5:{md5}":
        raise SystemExit(f"Zenodo has {key} with checksum {entry.get('checksum')}, the local zip md5:{md5}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pack the tables and publish them as a new version on Zenodo.")
    parser.add_argument("--upload", action="store_true", help="make a new version on Zenodo, left as a draft")
    parser.add_argument("--publish", action="store_true", help="with --upload: publish it (cannot be undone)")
    parser.add_argument("--version", default=date.today().isoformat(),
                        help="version label shown on Zenodo (default: today's date)")
    args = parser.parse_args(argv)
    if args.publish and not args.upload:
        parser.error("--publish needs --upload")

    description = ZENODO_DESCRIPTION.read_text(encoding="utf-8").strip()
    md5 = pack_archive(ARCHIVE_FILES, ARCHIVE_ZIP, ARCHIVE_FOLDER)
    print(f"{ARCHIVE_ZIP}: {ARCHIVE_ZIP.stat().st_size / 1e6:.1f} MB, MD5 {md5}")

    session = requests.Session()
    session.auth = TokenAuth()
    latest, files = latest_version(session)
    meta = latest["metadata"]
    print(f"Latest version on Zenodo: {latest['links']['self_html']} (published {meta['publication_date']}, "
          f"version {meta.get('version', '-')})")
    for key, remote in files.items():
        print(f"  {key}: MD5 {remote}")
    if files == {ARCHIVE_ZIP.name: md5}:
        print("Same zip as the local one: nothing to upload.")
        return
    print("The local zip differs.")
    if not args.upload:
        print("Run with --upload to make a new version (a draft, to check before publishing).")
        return

    session.auth = TokenAuth(zenodo_token())
    draft = call(session, "POST", f"{API}/records/{latest['id']}/versions", "new version", headers=RDM_JSON)
    draft_id = draft["id"]
    link = draft.get("links", {}).get("self_html", f"{ZENODO}/uploads/{draft_id}")
    print(f"New version (draft): {link}")
    replace_files(session, draft_id, ARCHIVE_ZIP, md5)
    print(f"  uploaded {ARCHIVE_ZIP.name}")
    draft = call(session, "GET", f"{API}/records/{draft_id}/draft", "draft", headers=RDM_JSON)
    saved = call(session, "PUT", f"{API}/records/{draft_id}/draft", "metadata",
                 json=draft_body(draft, date.today().isoformat(), args.version, description), headers=RDM_JSON)
    if saved.get("errors"):
        raise SystemExit(f"Zenodo did not take all metadata: {saved['errors']}\n"
                         f"  Fix them in the draft ({link}) or delete it there.")
    print(f"  publication date {saved['metadata']['publication_date']}, version {saved['metadata']['version']}")

    if not args.publish:
        print("Check the draft at the link above, then click Publish there (or rerun with --upload --publish).")
        return
    record = call(session, "POST", f"{API}/records/{draft_id}/draft/actions/publish", "publish", headers=RDM_JSON)
    print(f"Published: https://doi.org/{record['pids']['doi']['identifier']} (this version); "
          f"https://doi.org/{latest['parent']['pids']['doi']['identifier']} (all versions)")


if __name__ == "__main__":
    main()
