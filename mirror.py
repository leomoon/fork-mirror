#!/usr/bin/env python3
"""Sync selected mirror_<upstream-name> forks and mirror new upstream releases."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


REPOSITORIES = (
    "craft-libs", "craft-ai-integrations", "artcraft-services",
    "craft-common-actions", "designcraft", "photocraft", "pdfcraft",
    "filmcraft", "figcraft", "vectorcraft", "effectcraft", "deckcraft",
    "lightcraft", "cadcraft", "gridcraft", "soundcraft", "wordcraft",
    "craft-launcher", "artcraft", "craft-fonts", "OCTR-NitroFueled-PC",
    "solidcraft", "3x-ui", "metube", "easy-markdown-editor",
    "Microsoft-Activation-Scripts", "Ryty", "AnyPS5",
    "texturecraft", "materialcraft", "craft-anything", "anicraft", "mailcraft",
    "fontcraft", "loopcraft",
)

PARENTS = {
    "OCTR-NitroFueled-PC": "Ryu7w7/OCTR-NitroFueled-PC",
    "solidcraft": "tangency-labs/solidcraft",
    "3x-ui": "MHSanaei/3x-ui",
    "metube": "alexta69/metube",
    "easy-markdown-editor": "Ionaru/easy-markdown-editor",
    "Microsoft-Activation-Scripts": "massgravel/Microsoft-Activation-Scripts",
    "Ryty": "aarvsn/Ryty",
    "AnyPS5": "boykopovar/AnyPS5",
    "mailcraft": "UCS-Care-Group/mailcraft",
}


def parent_repo(repo):
    return PARENTS.get(repo, f"storytold/{repo}")


def mirror_repo(repo):
    return f"mirror_{repo}"


def gh(*args, payload=None, retries=0):
    for attempt in range(retries + 1):
        result = subprocess.run(
            ["gh", *args], input=json.dumps(payload) if payload is not None else None,
            capture_output=True, text=True, check=False,
        )
        if not result.returncode:
            return result.stdout
        error = result.stderr.strip() or result.stdout.strip()
        transient = (
            "HTTP 5" in error
            or "HTTP 429" in error
            or "secondary rate limit" in error.lower()
            or ("HTTP 404" in error and "uploads.github.com" in error)
        )
        if not transient or attempt == retries:
            raise RuntimeError(error)
        delay = 5 * 2 ** attempt
        print(
            f"Transient GitHub error; retrying in {delay} seconds "
            f"({attempt + 1}/{retries}): {error}",
            file=sys.stderr, flush=True,
        )
        time.sleep(delay)


def list_releases(repo):
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"))
    return [release for page in pages for release in page]


def post_json(endpoint, payload):
    return json.loads(gh("api", "-X", "POST", endpoint, "--input", "-", payload=payload))


def parse_time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def ensure_tag(repo, tag):
    encoded = urllib.parse.quote(tag, safe="")
    try:
        gh("api", f"repos/leomoon/{mirror_repo(repo)}/git/ref/tags/{encoded}")
        return
    except RuntimeError as error:
        if "404" not in str(error):
            raise
    source = json.loads(gh("api", f"repos/{parent_repo(repo)}/git/ref/tags/{encoded}"))
    payload = {"ref": f"refs/tags/{tag}", "sha": source["object"]["sha"]}
    try:
        post_json(f"repos/leomoon/{mirror_repo(repo)}/git/refs", payload)
    except RuntimeError:
        # A signed tag object may not yet be in the fork's object store.
        if source["object"]["type"] != "tag":
            raise
        tag_object = json.loads(
            gh("api", f"repos/{parent_repo(repo)}/git/tags/{payload['sha']}")
        )
        if tag_object["object"]["type"] != "commit":
            raise
        payload["sha"] = tag_object["object"]["sha"]
        post_json(f"repos/leomoon/{mirror_repo(repo)}/git/refs", payload)


def create_draft(repo, release):
    return post_json(
        f"repos/leomoon/{mirror_repo(repo)}/releases",
        {
            "tag_name": release["tag_name"],
            "name": release.get("name") or "",
            "body": release.get("body") or "",
            "draft": True,
            "prerelease": bool(release.get("prerelease")),
        },
    )


def download_asset(asset, path):
    url = asset["browser_download_url"]
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise ValueError(f"Unexpected download URL for {asset['name']!r}")
    expected_size = asset["size"]
    digest = asset.get("digest") or ""
    expected_hash = digest.partition(":")[2] if digest.startswith("sha256:") else None
    last_error = None
    for attempt in range(5):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "github-fork-release-mirror"}
            )
            hasher = hashlib.sha256() if expected_hash else None
            size = 0
            with urllib.request.urlopen(request, timeout=120) as source, path.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
                    size += len(chunk)
                    if hasher:
                        hasher.update(chunk)
            if size != expected_size:
                raise IOError(f"Expected {expected_size} bytes, received {size}")
            if hasher and hasher.hexdigest() != expected_hash:
                raise IOError("SHA-256 digest mismatch")
            return
        except Exception as error:
            last_error = error
            path.unlink(missing_ok=True)
            if attempt < 4:
                delay = 2 ** (attempt + 1)
                print(
                    f"Asset download failed; retrying in {delay} seconds "
                    f"({attempt + 1}/4): {asset['name']}: {error}",
                    file=sys.stderr, flush=True,
                )
                time.sleep(delay)
    raise RuntimeError(f"{asset['name']}: {last_error}")


def stable_release(release):
    if release.get("draft") or release.get("prerelease") or not release.get("published_at"):
        return False
    # Some upstreams publish experimental builds without setting prerelease=true.
    experimental = re.compile(
        r"(?:^|[^a-z])(?:nightly|alpha|beta|rc|pre|preview|dev|devel|development|"
        r"snapshot|canary|experimental|test|testing|unstable|untagged|release[ _-]*candidate)"
        r"(?=$|[^a-z])",
        re.IGNORECASE,
    )
    return not any(
        experimental.search(release.get(field) or "") for field in ("tag_name", "name")
    )


def release_complete(source, target):
    if not target or target.get("draft"):
        return False
    target_assets = {asset["name"]: asset for asset in target.get("assets", [])}
    return all(
        (current := target_assets.get(asset["name"]))
        and current["size"] == asset["size"]
        and (not asset.get("digest") or current.get("digest") == asset["digest"])
        for asset in source.get("assets", [])
    )


def mirror_release(repo, source, existing, temp_root):
    tag = source["tag_name"]
    ensure_tag(repo, tag)
    target = existing or create_draft(repo, source)
    target_assets = {asset["name"]: asset for asset in target.get("assets", [])}
    uploaded = 0
    for asset in source.get("assets", []):
        name = asset["name"]
        if name in ("", ".", "..") or Path(name).name != name or "\\" in name:
            raise ValueError(f"Unsafe asset name: {name!r}")
        current = target_assets.get(name)
        if (
            current and current["size"] == asset["size"]
            and (not asset.get("digest") or current.get("digest") == asset["digest"])
        ):
            continue
        with tempfile.TemporaryDirectory(dir=temp_root) as directory:
            path = Path(directory) / name
            download_asset(asset, path)
            command = [
                "release", "upload", tag, str(path), "-R", f"leomoon/{mirror_repo(repo)}",
                "--clobber",
            ]
            gh(*command, retries=4)
            uploaded += 1
    if target.get("draft"):
        gh("release", "edit", tag, "-R", f"leomoon/{mirror_repo(repo)}", "--draft=false")
    return uploaded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", required=True, help="Only mirror releases published on or after this UTC timestamp")
    parser.add_argument("--recent-days", type=int, help="Also limit completed-release checks to this many recent days")
    parser.add_argument("--sync-only", action="store_true", help="Sync branches without mirroring releases")
    parser.add_argument("--temp-dir", type=Path, default=Path(__file__).resolve().parent / "tmp")
    args = parser.parse_args()
    since = parse_time(args.since)
    if args.recent_days is not None:
        if args.recent_days < 1:
            parser.error("--recent-days must be at least 1")
        since = max(since, datetime.now(timezone.utc) - timedelta(days=args.recent_days))
    if not args.sync_only:
        args.temp_dir.mkdir(parents=True, exist_ok=True)
    failures = []
    for repo in REPOSITORIES:
        try:
            gh("repo", "sync", f"leomoon/{mirror_repo(repo)}", "--force", retries=4)
            print(f"Synced leomoon/{mirror_repo(repo)}", flush=True)
        except Exception as error:
            failures.append(f"Sync leomoon/{mirror_repo(repo)}: {error}")
            print(failures[-1], file=sys.stderr, flush=True)
        if args.sync_only:
            continue
        try:
            fork_releases = {
                r["tag_name"]: r for r in list_releases(f"leomoon/{mirror_repo(repo)}")
            }
            draft_tags = {
                tag for tag, release in fork_releases.items() if release.get("draft")
            }
            source_releases = [
                release for release in list_releases(parent_repo(repo))
                if stable_release(release)
                and (
                    release["tag_name"] in draft_tags
                    or parse_time(release["published_at"]) >= since
                )
            ]
            if not source_releases:
                continue
        except Exception as error:
            failures.append(f"List {repo} releases: {error}")
            print(failures[-1], file=sys.stderr, flush=True)
            continue
        for release in sorted(source_releases, key=lambda r: r["published_at"]):
            existing = fork_releases.get(release["tag_name"])
            if release_complete(release, existing):
                print(f"Already mirrored {repo}/{release['tag_name']}", flush=True)
                continue
            try:
                uploaded = mirror_release(
                    repo, release, existing, args.temp_dir
                )
                print(
                    f"Mirrored {repo}/{release['tag_name']} "
                    f"({uploaded} new or changed assets)", flush=True,
                )
            except Exception as error:
                failures.append(f"Mirror {repo}/{release['tag_name']}: {error}")
                print(failures[-1], file=sys.stderr, flush=True)
    if failures:
        print(f"Finished with {len(failures)} errors", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
