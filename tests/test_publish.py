import pytest
from huggingface_hub.utils import filter_repo_objects

from ogdl import publish
from ogdl.sources import SOURCES
from ogdl.store import Store

FILES = [
    "manifest.parquet",
    "raw/toy/2026/01/01/x-000.json.zst",
    "tables/toy/recalls/x.parquet",
    "tables/toy/recalls/x.parquet.tmp",
    ".cache/huggingface/download/manifest.parquet.metadata",
    "README.md",
]


class FakeApi:
    calls = {}

    def dataset_info(self, repo):
        return type("Info", (), {"sha": "abc"})

    def upload_file(self, **kwargs):
        self.calls["page"] = kwargs["path_or_fileobj"], kwargs["path_in_repo"]

    def upload_folder(self, **kwargs):
        self.calls.update(kwargs)


def test_push_uploads_only_finished_data_files(tmp_path, monkeypatch):
    monkeypatch.setenv("OGDL_HF_REPO", "someone/data")
    monkeypatch.setattr(publish, "HfApi", FakeApi)
    publish.push(Store(tmp_path))
    call = FakeApi.calls
    sent = filter_repo_objects(FILES, allow_patterns=call["allow_patterns"], ignore_patterns=call["ignore_patterns"])
    assert list(sent) == FILES[:3]
    assert call["page"] == (publish.CARD, "README.md")


@pytest.mark.parametrize("source", SOURCES.values(), ids=lambda source: source.name)
def test_dataset_page_credits_every_publisher(source):
    page = publish.CARD.read_text(encoding="utf-8")
    needs_no_link = source.license.startswith(("US-", "CC0"))
    assert needs_no_link or source.license_url in page


def test_pull_pins_the_revision_and_skips_raw(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setenv("OGDL_HF_REPO", "someone/data")
    monkeypatch.setattr(publish, "HfApi", FakeApi)
    monkeypatch.setattr(publish, "snapshot_download", lambda repo, **kwargs: seen.update(kwargs))
    publish.pull(Store(tmp_path))
    assert seen["revision"] == "abc"
    assert list(filter_repo_objects(FILES, allow_patterns=seen["allow_patterns"])) == [FILES[0], *FILES[2:4]]


def test_repo_must_be_named(tmp_path, monkeypatch):
    monkeypatch.delenv("OGDL_HF_REPO", raising=False)
    with pytest.raises(SystemExit, match="OGDL_HF_REPO"):
        publish.pull(Store(tmp_path))
