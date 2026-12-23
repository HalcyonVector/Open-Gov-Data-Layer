"""Copies the data folder to and from a Hugging Face dataset repository.

OGDL_HF_REPO names the dataset (owner/name). HF_TOKEN must allow writing to it.
"""

import os

from huggingface_hub import HfApi, snapshot_download

from ogdl.store import Store

#: Raw payloads are not needed to continue collecting, so a pull leaves them behind.
STATE = ["tables/**", "manifest.parquet"]
PUBLISHED = ["raw/**", *STATE]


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
    HfApi().upload_folder(
        repo_id=_repo(),
        repo_type="dataset",
        folder_path=store.root,
        allow_patterns=PUBLISHED,
        ignore_patterns=["*.tmp"],
        commit_message="Update collected data",
    )
