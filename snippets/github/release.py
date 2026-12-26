"""Read GitHub release assets and download them through Firefox."""

from urllib.parse import quote

exec(open("snippets/github/api.py").read())
exec(open("snippets/common/download.py").read())


def github_release_asset_url(asset):
    """Return the download URL for a release asset dict or URL string; empty input raises ValueError.

    Asset dicts carry browser_download_url; the API 'url' needs an Accept header, so browser_download_url is
    preferred.
    """
    if isinstance(asset, str):
        url = asset
    elif isinstance(asset, dict):
        url = asset.get("browser_download_url") or asset.get("url") or ""
    else:
        url = ""
    if not url:
        raise ValueError("github_release_asset_url: give an asset dict or download URL")
    return url


def github_repo_release_asset(driver, slug, name, tag=None, timeout=60):
    """Return the release asset dict whose name matches exactly; tag None means the latest release.

    Raises RuntimeError when the release or asset is missing, listing a few asset names that do exist.
    """
    # Reads the release through the API instead of scraping HTML. Checksums usually live in a small .dgst,
    # .sha256 or sums asset rather than the release body.
    slug = str(slug).strip("/")
    if tag is None:
        release = github_api_get(driver, _github_repo_path(slug) + "/releases/latest", timeout=timeout)
    else:
        release = github_api_get(driver,
                                 _github_repo_path(slug) + "/releases/tags/" + quote(str(tag).strip(), safe=""),
                                 timeout=timeout)
    assets = release.get("assets") or []
    for asset in assets:
        if asset.get("name") == name:
            print("GITHUB_ASSET: %s @ %s (%s bytes)" % (name, release.get("tag_name", "?"), asset.get("size", "?")))
            return asset
    names = ", ".join(asset.get("name", "?") for asset in assets[:8])
    raise RuntimeError("github_repo_release_asset: no asset %r in %s @ %s (have: %s)" %
                       (name, slug, release.get("tag_name", "?"), names))


def github_download_release_asset(driver, asset, directory=None, timeout=120, min_size=1):
    """Download a GitHub release asset through Firefox and return the finished local file path."""
    # fetch_text/fetch_bytes cannot read release assets: browser_download_url redirects to a cross-origin
    # asset host, and the API asset URL either redirects there or returns JSON metadata with Accept:
    # application/vnd.github.raw. Firefox's download flow is the working path; common/download.py snapshots
    # the directory and waits for the renamed finished file instead of a .part.
    path = download_url(driver,
                        github_release_asset_url(asset),
                        directory=directory,
                        timeout=timeout,
                        min_size=min_size)
    print("GITHUB_ASSET_DOWNLOAD: %s" % path)
    return path


def github_read_release_asset(driver, asset, directory=None, timeout=120, encoding="utf-8"):
    """Download and return the text of a small release asset such as .dgst, .sha256 or .txt.

    For binary assets use github_download_release_asset; invalid text raises UnicodeDecodeError.
    """
    path = github_download_release_asset(driver, asset, directory=directory, timeout=timeout)
    with open(path, "r", encoding=encoding) as handle:
        text = handle.read()
    print("GITHUB_ASSET_TEXT: %s -> %d chars" % (path, len(text)))
    return text
