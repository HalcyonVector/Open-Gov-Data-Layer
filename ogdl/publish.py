"""Copies the data folder to and from a Hugging Face dataset repository.

OGDL_HF_REPO names the dataset (owner/name). HF_TOKEN must allow writing to it.
"""

import os
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

from ogdl.store import Store

#: Raw payloads are not needed to continue collecting, so a pull leaves them behind.
STATE = ["tables/**", "manifest.parquet"]
PUBLISHED = ["raw/**", *STATE]
#: The dataset's front page. It credits every publisher, so update it when adding a source.
CARD = Path(__file__).with_name("dataset_card.md")


def _repo() -> str:
    repo = os.environ.get("OGDL_HF_REPO", "").strip()
    if not repo:
        raise SystemExit("Set OGDL_HF_REPO to the dataset repository, for example owner/open-gov-data-layer")
    return repo


def pull(store: Store) -> None:
    """Fetch the published state. Must succeed before collecting, or every record would look new."""
    repo = _repo()
    # Ask for the revision first: offline, snapshot_download can fall back to stale local files.
    revision = HfApi().dataset_info(repo).sha
    snapshot_download(repo, repo_type="dataset", revision=revision, allow_patterns=STATE, local_dir=store.root)


def push(store: Store) -> None:
    """Upload new files. Nothing already published is deleted."""
    api, repo = HfApi(), _repo()
    api.upload_file(
        path_or_fileobj=CARD,
        path_in_repo="README.md",
        repo_id=repo,
        repo_type="dataset",
        commit_message="Update dataset page",
    )
    api.upload_folder(
        repo_id=repo,
        repo_type="dataset",
        folder_path=store.root,
        allow_patterns=PUBLISHED,
        ignore_patterns=["*.tmp"],
        commit_message="Update collected data",
    )
