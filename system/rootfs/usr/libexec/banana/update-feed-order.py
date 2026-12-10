"""Normalize release asset members for the BusyBox feed reader."""
import json
import sys

with open(sys.argv[1], encoding="utf-8-sig") as stream:
    releases = json.load(stream)
if not isinstance(releases, list):
    raise ValueError("not a release list")
for release in releases:
    if not isinstance(release, dict):
        raise ValueError("not a release object")
    assets = release.get("assets", [])
    if not isinstance(assets, list):
        raise ValueError("not a release asset list")
    for asset in assets:
        if not isinstance(asset, dict):
            raise ValueError("not a release asset object")
        size = asset.pop("size", 0)
        url = asset.pop("browser_download_url", "")
        asset.clear()
        asset["size"] = size if isinstance(size, int) and size >= 0 else 0
        asset["browser_download_url"] = url if isinstance(url, str) else ""
json.dump(releases, sys.stdout, ensure_ascii=False, separators=(",", ":"))
