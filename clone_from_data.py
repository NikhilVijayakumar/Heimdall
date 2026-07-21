from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from dotenv import load_dotenv


def _safe_team_folder(name: str) -> str:
    cleaned = re.sub(r"[^\w\-. ]+", "", name.strip())
    cleaned = re.sub(r"\s+", "-", cleaned)
    return cleaned or "unknown-team"


def _load_entries(data_file: Path) -> list[dict[str, Any]]:
    with data_file.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise ValueError(f"Expected a JSON list in {data_file}, got {type(payload).__name__}")
    return [entry for entry in payload if isinstance(entry, dict)]


def _extract_repo_urls(entry: dict[str, Any]) -> tuple[str | None, str | None]:
    ssh_url = entry.get("repo_ssh")
    https_url = entry.get("repo_https")
    ssh = ssh_url.strip() if isinstance(ssh_url, str) and ssh_url.strip() else None
    https = https_url.strip() if isinstance(https_url, str) and https_url.strip() else None
    if ssh is None and https is None:
        raise ValueError("Missing repository URL: provide 'repo_ssh' and/or 'repo_https'")
    return ssh, https


def _extract_team_name(entry: dict[str, Any], index: int) -> str:
    team_name = entry.get("team_name") or entry.get("team")
    if not isinstance(team_name, str) or not team_name.strip():
        return f"team-{index}"
    return _safe_team_folder(team_name)


def _run_git(command: list[str], dry_run: bool, display_command: str) -> None:
    if dry_run:
        print("DRY-RUN:", display_command)
        return
    subprocess.run(command, check=True)


def _resolve_credentials(hostname: str) -> tuple[str | None, str | None]:
    host = hostname.lower()
    if "github.com" in host:
        username = os.getenv("HEIMDALL_GITHUB_USERNAME") or os.getenv("HEIMDALL_GIT_USERNAME")
        password = os.getenv("HEIMDALL_GITHUB_PASSWORD") or os.getenv("HEIMDALL_GIT_PASSWORD")
        return username, password
    if "gitlab" in host:
        username = os.getenv("HEIMDALL_GITLAB_USERNAME") or os.getenv("HEIMDALL_GIT_USERNAME")
        password = os.getenv("HEIMDALL_GITLAB_PASSWORD") or os.getenv("HEIMDALL_GIT_PASSWORD")
        return username, password
    return os.getenv("HEIMDALL_GIT_USERNAME"), os.getenv("HEIMDALL_GIT_PASSWORD")


def _build_https_clone_url(https_url: str) -> str:
    split = urlsplit(https_url)
    hostname = split.hostname or ""
    username, password = _resolve_credentials(hostname)
    if not username or not password:
        return https_url

    quoted_username = quote(username, safe="")
    quoted_password = quote(password, safe="")
    netloc_without_auth = split.netloc.rsplit("@", 1)[-1]
    authenticated_netloc = f"{quoted_username}:{quoted_password}@{netloc_without_auth}"
    return urlunsplit((split.scheme, authenticated_netloc, split.path, split.query, split.fragment))


def clone_from_data(data_file: Path, output_root: Path, dry_run: bool) -> None:
    entries = _load_entries(data_file)
    output_root.mkdir(parents=True, exist_ok=True)

    for index, entry in enumerate(entries, start=1):
        ssh_url, https_url = _extract_repo_urls(entry)
        repo_path = entry.get("repo_path")
        if isinstance(repo_path, str) and repo_path.strip():
            target_dir = output_root / repo_path.strip()
        else:
            team_folder_name = _extract_team_name(entry, index)
            target_dir = output_root / team_folder_name

        if target_dir.exists():
            print(f"[{index}] Skipping {target_dir.name}: target exists -> {target_dir}")
            continue

        clone_sources: list[tuple[str, str, str]] = []
        if ssh_url is not None:
            clone_sources.append(
                ("SSH", ssh_url, f"git clone {ssh_url} {target_dir}"),
            )
        if https_url is not None:
            clone_sources.append(
                (
                    "HTTPS",
                    _build_https_clone_url(https_url),
                    f"git clone {https_url} {target_dir}",
                ),
            )

        last_error: subprocess.CalledProcessError | None = None
        cloned = False
        for source_type, source_url, display_command in clone_sources:
            print(f"[{index}] Trying {source_type} clone -> {target_dir}")
            try:
                _run_git(
                    ["git", "clone", source_url, str(target_dir)],
                    dry_run=dry_run,
                    display_command=display_command,
                )
                cloned = True
                break
            except subprocess.CalledProcessError as error:
                last_error = error
                print(f"[{index}] {source_type} clone failed: exit code {error.returncode}")
                if target_dir.exists():
                    shutil.rmtree(target_dir)

        if not cloned and last_error is not None:
            raise RuntimeError(f"Failed to clone repository '{target_dir.name}'") from last_error


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description=(
            "Clone repositories from config/data.json into .heimdall/<team-name> using "
            "SSH first, then HTTPS."
        )
    )
    parser.add_argument(
        "--data-file",
        type=Path,
        default=Path("config") / "data.json",
        help="Path to JSON file containing repository entries.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(".heimdall"),
        help="Root folder where team repositories are cloned.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show clone commands without executing them.",
    )
    args = parser.parse_args()

    clone_from_data(
        data_file=args.data_file,
        output_root=args.output_root,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
