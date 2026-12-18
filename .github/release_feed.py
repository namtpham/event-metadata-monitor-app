"""Add a published release to versions.json (the home page's "What's new" and
the app's update check read it). Run by .github/workflows/release-feed.yml
when a release is published; by hand: python .github/release_feed.py v2.0.3

The release must carry the app's zip, EventMetadataMonitor_<version>_<yyyymmdd>.zip:
its name, size and SHA-256 go into the entry (the app's Update now checks
the zip against them). The notes are those listed for the version in
.github/release-notes.json, else the release description's "- " lines.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "namtpham/event-metadata-monitor-app")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(ROOT, "versions.json")
NOTES = os.path.join(ROOT, ".github", "release-notes.json")


def api(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}",
                                 headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def sha256_of(url):
    h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=300) as r:
        for block in iter(lambda: r.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def notes_for(version, body):
    try:
        with open(NOTES, encoding="utf-8") as f:
            listed = json.load(f).get(version)
        if listed:
            return listed
    except (OSError, ValueError):
        pass
    out = []
    for line in (body or "").splitlines():
        m = re.match(r"\s*[-*]\s+(.*\S)", line)
        if m and not re.search(r"(?i)^\*\*(from|new install)", m.group(1)):
            out.append(re.sub(r"\*\*|`", "", m.group(1)))
    return out


def main(tag):
    version = tag.lstrip("v")
    rel = api(f"releases/tags/{tag}")
    pat = re.compile(r"EventMetadataMonitor_" + re.escape(version) + r"_\d{8}\.zip")
    zips = sorted((a for a in rel.get("assets", []) if pat.fullmatch(a["name"])),
                  key=lambda a: a["name"], reverse=True)
    if not zips:
        sys.exit(f"release {tag} has no EventMetadataMonitor_{version}_<yyyymmdd>.zip: "
                 "versions.json not changed (attach the zip, then run this again)")
    a = zips[0]
    digest = a.get("digest") or ""
    sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else sha256_of(a["browser_download_url"])
    notes = notes_for(version, rel.get("body"))
    if not notes:
        sys.exit(f"no notes for {version} in .github/release-notes.json or the release description")
    with open(FEED, encoding="utf-8") as f:
        feed = json.load(f)
    feed["releases"] = [r for r in feed.get("releases", []) if r.get("version") != version]
    feed["releases"].insert(0, {
        "version": version,
        "date": (rel.get("published_at") or rel.get("created_at") or "")[:10],
        "notes": notes,
        "download": {
            "name": a["name"], "size": a["size"],
            "url": f"https://github.com/{REPO}/releases/download/{tag}/{a['name']}",
            "sha256": sha,
        },
    })
    feed["releases"].sort(key=lambda r: tuple(int(p) for p in r["version"].split(".")), reverse=True)
    feed["latest"] = feed["releases"][0]["version"]
    with open(FEED, "w", encoding="utf-8") as f:
        json.dump(feed, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"versions.json: {version} ({a['name']}, {a['size']:,} bytes, sha256 {sha[:16]}...), "
          f"latest is {feed['latest']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
