"""
release_zenodo.py without Zenodo: the zip, the token and the body of the request that
saves the draft. No request is sent.
"""
import os
import re
import zipfile

import pytest

import release_zenodo
from common.paths import ZENODO_DESCRIPTION, ZENODO_DIR


def test_pack_archive_same_files_same_zip(tmp_path):
    table, readme = tmp_path / "table.csv", tmp_path / "README.md"
    table.write_text("plot_id,x\n1,2\n")
    readme.write_text("readme\n")
    first = release_zenodo.pack_archive([readme, table], tmp_path / "one.zip", "folder")
    os.utime(table, (0, 0))  # another file date: same zip
    second = release_zenodo.pack_archive([readme, table], tmp_path / "two.zip", "folder")
    assert first == second == release_zenodo.md5sum(tmp_path / "one.zip")
    with zipfile.ZipFile(tmp_path / "one.zip") as z:
        assert z.namelist() == ["folder/README.md", "folder/table.csv"]
        assert z.read("folder/table.csv") == b"plot_id,x\n1,2\n"


def test_pack_archive_missing_file(tmp_path):
    with pytest.raises(SystemExit, match="missing: .*absent.csv"):
        release_zenodo.pack_archive([tmp_path / "absent.csv"], tmp_path / "a.zip", "folder")


def test_token_from_environment_or_netrc(tmp_path, monkeypatch):
    monkeypatch.setenv("ZENODO_TOKEN", "from-env")
    assert release_zenodo.zenodo_token() == "from-env"
    monkeypatch.delenv("ZENODO_TOKEN")
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(SystemExit, match="no Zenodo token"):
        release_zenodo.zenodo_token()
    netrc_file = tmp_path / ".netrc"
    netrc_file.write_text("machine zenodo.org password from-netrc\n")
    netrc_file.chmod(0o600)
    assert release_zenodo.zenodo_token() == "from-netrc"


def test_draft_body():
    # as GET /api/records/<id>/draft returns a new version of the record (shortened)
    draft = {
        "id": "2", "links": {"self": "..."}, "is_draft": True,
        "access": {"record": "public", "files": "public", "embargo": {"active": False, "reason": None},
                   "status": "open"},
        "files": {"enabled": True, "entries": {}},
        "pids": {},
        "custom_fields": {},
        "metadata": {
            "resource_type": {"id": "dataset", "title": {"en": "Dataset"}},
            "creators": [{"person_or_org": {"type": "personal", "name": "Doe, Jane",
                                            "identifiers": [{"identifier": "0000-0000-0000-0000",
                                                             "scheme": "orcid"}]},
                          "affiliations": [{"id": "04t3en479", "name": "KIT",
                                            "identifiers": [{"identifier": "04t3en479", "scheme": "ror"}]}]}],
            "title": "Tables",
            "publisher": "Zenodo",
            "subjects": [{"subject": "forest dynamics"}],
            "rights": [{"id": "cc-by-4.0", "title": {"en": "CC BY 4.0"}, "icon": "cc-by-icon",
                        "props": {"scheme": "spdx"}}],
            "description": "<p>Input tables</p>",
        },
    }
    body = release_zenodo.draft_body(draft, "2026-12-16", "v2", "<p>New description</p>")
    assert set(body) == {"access", "files", "metadata", "custom_fields", "pids"}
    assert body["access"] == {"record": "public", "files": "public", "embargo": {"active": False, "reason": None}}
    m = body["metadata"]
    assert m["resource_type"] == {"id": "dataset"}
    assert m["rights"] == [{"id": "cc-by-4.0"}]
    assert m["creators"][0]["affiliations"] == [{"id": "04t3en479"}]
    assert m["creators"][0]["person_or_org"] == draft["metadata"]["creators"][0]["person_or_org"]
    assert m["subjects"] == [{"subject": "forest dynamics"}]
    assert (m["publication_date"], m["version"]) == ("2026-12-16", "v2")
    assert m["description"] == "<p>New description</p>"
    assert "publication_date" not in draft["metadata"]  # the draft itself is not changed
    assert draft["metadata"]["description"] == "<p>Input tables</p>"


def test_description_file_matches_archive_readme(repo_root):
    """The counts of zenodo/description.html (rows, plots, species) are those of zenodo/README.md."""
    def without_thousands_commas(text):  # 20,681 → 20681
        return re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)

    description = without_thousands_commas((repo_root / ZENODO_DESCRIPTION).read_text(encoding="utf-8"))
    readme = without_thousands_commas((repo_root / ZENODO_DIR / "README.md").read_text(encoding="utf-8"))
    counts = set(re.findall(r"\b(\d+) (?:rows|plots|species|with)\b", description))  # 20681 rows, 3116 with ...
    assert counts and counts <= set(re.findall(r"\d+", readme))
    last_month = re.search(r"January 1979 – (\w+ \d{4})", readme).group(1)
    assert f"January 1979 – {last_month}" in description
