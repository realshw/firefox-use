"""Read Firefox's sessionstore backup and reopen its tabs in the live browser."""

import glob
import json
import os

from selenium.common.exceptions import TimeoutException, WebDriverException


def _sessionstore_path(path=None, profile=None, backup="recovery.jsonlz4"):
    if path:
        return os.path.expanduser(path)
    if profile:
        roots = [os.path.expanduser(profile)]
    else:
        config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        roots = glob.glob(os.path.join(config_home, "mozilla", "firefox", "*"))
        roots += glob.glob(os.path.expanduser("~/.mozilla/firefox/*"))
    candidates = []
    for root in roots:
        candidates.extend([
            os.path.join(root, "sessionstore-backups", backup),
            os.path.join(root, backup),
        ])
    paths = [candidate for candidate in candidates if os.path.isfile(candidate)]
    if not paths:
        raise FileNotFoundError("sessionstore: no %s under %s" % (backup, ", ".join(roots) or "Firefox profiles"))
    return max(paths, key=os.path.getmtime)


def _load_sessionstore(path):
    try:
        import lz4.block
    except ImportError as exc:
        raise RuntimeError("sessionstore: install lz4 (python-lz4) to read mozLz4") from exc
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] != b"mozLz40\0":
        raise ValueError("sessionstore: not a mozLz4 file: %s" % path)
    size = int.from_bytes(raw[8:12], "little")
    return json.loads(lz4.block.decompress(raw[12:], uncompressed_size=size))


def sessionstore_urls(path=None, profile=None, backup="recovery.jsonlz4", window=0):
    """Return the displayed-entry URLs of one window from Firefox's sessionstore backup.

    Without `path` or `profile`, picks the newest backup under the Firefox profiles. Skips empty tabs and
    entries without a URL; `window` selects the window index.
    """
    # Without path or profile, picks the newest backup under the Firefox profiles in
    # ~/.config/mozilla/firefox (not ~/.mozilla/firefox).
    data = _load_sessionstore(_sessionstore_path(path=path, profile=profile, backup=backup))
    windows = data.get("windows") or []
    if not windows:
        return []
    tabs = windows[window].get("tabs") or []
    urls = []
    for tab in tabs:
        entries = tab.get("entries") or []
        if not entries:
            continue
        # A tab's `index` is one-based; when absent, the last history entry is the displayed one.
        index = tab.get("index", len(entries))
        if not isinstance(index, int) or not 1 <= index <= len(entries):
            index = len(entries)
        url = entries[index - 1].get("url")
        if url:
            urls.append(url)
    return urls


def sessionstore_restore(driver, urls=None, timeout=12, path=None, profile=None, backup="recovery.jsonlz4"):
    """Open each URL in a new tab and return [{url, title, status, current_url}], absorbing load timeouts.

    `urls` defaults to sessionstore_urls(path=..., profile=...); restores the page-load timeout to 30 on
    exit.
    """
    if urls is None:
        urls = sessionstore_urls(path=path, profile=profile, backup=backup)
    rows = []
    # Each URL gets its own tab instead of going through goto(), so pages already open on the same host are
    # neither reused nor overwritten. One hanging subresource would stall every later tab, so lower the
    # page-load ceiling for the loop.
    driver.set_page_load_timeout(timeout)
    try:
        for url in urls:
            # Firefox refuses driver.get() on about: pages in a content context; record them as SKIP.
            if url.startswith("about:"):
                rows.append({"url": url, "title": "", "status": "SKIP", "current_url": ""})
                print("SKIP about page | %s" % url[:60])
                continue
            driver.switch_to.new_window("tab")
            try:
                driver.get(url)
                status = "OK"
            except TimeoutException:
                # A timeout keeps the rendered page with status TIMEOUT.
                status = "TIMEOUT"
            try:
                title = (driver.title or "").strip()
                current = driver.current_url or ""
            except WebDriverException:
                title = ""
                current = url
            rows.append({"url": url, "title": title, "status": status, "current_url": current})
            print("%s %s | %s" % (status, title[:40], url[:60]))
        print("RESTORED %d | handles %d" % (len(rows), len(driver.window_handles)))
        return rows
    finally:
        driver.set_page_load_timeout(30)
