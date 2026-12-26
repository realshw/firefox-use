"""Download a url through Firefox's own download flow and wait for the finished file."""

import os
from urllib.parse import unquote, urlsplit
from selenium.common.exceptions import TimeoutException, WebDriverException

exec(open("snippets/common/session.py").read())
exec(open("snippets/common/wait.py").read())

DOWNLOAD_DIR_DEFAULT = os.path.join(os.path.expanduser("~"), "Downloads")


def _download_dir(directory):
    directory = directory or DOWNLOAD_DIR_DEFAULT
    os.makedirs(directory, exist_ok=True)
    return directory


def download_names(directory=None):
    """Names currently in the download directory, to pass as `before` to wait_download()."""
    # Snapshot before triggering a download: a finished file replaces Firefox's random .part name, and a
    # duplicate download gets a "(1)" suffix instead of overwriting the older file.
    directory = _download_dir(directory)
    try:
        return set(os.listdir(directory))
    except OSError:
        return set()


def wait_download(directory=None, before=None, timeout=120, min_size=1, tick=0.5, stable_ticks=2):
    """Wait for a new finished file and return its path; raises RuntimeError on timeout.

    Never returns a .part or dotfile. `before` is a download_names() snapshot; when omitted, files already
    present count as old.
    """
    directory = _download_dir(directory)
    before = download_names(directory) if before is None else set(before)

    # Firefox downloads into a random .part file and renames it when complete; a .part appearing is not a
    # finished download.
    def read():
        rows = []
        for name in os.listdir(directory):
            if name in before or name.startswith('.') or name.endswith(('.part', '.tmp')):
                continue
            path = os.path.join(directory, name)
            try:
                if not os.path.isfile(path):
                    continue
                size = os.path.getsize(path)
                if size < min_size:
                    continue
                rows.append((os.path.getmtime(path), path, size))
            except OSError:
                continue
        if not rows:
            return None
        rows.sort()
        return rows[-1][1], rows[-1][2]

    hit, settled = wait_value(read, timeout=timeout, tick=tick, stable_ticks=stable_ticks)
    if not settled:
        raise RuntimeError("download: no finished file in %s after %.0fs" % (directory, timeout))
    path, size = hit
    print("DOWNLOAD: %s (%d bytes)" % (path, size))
    return path


def download_url(driver, url, directory=None, timeout=120, min_size=1):
    """Navigate to url so Firefox downloads it, wait for the finished file, and return its path.

    The TimeoutException from driver.get() when a download starts instead of a page load is expected and
    absorbed.
    """
    directory = _download_dir(directory)
    # Snapshot first so an older same-named or "(1)" file is not mistaken for this download.
    before = download_names(directory)
    try:
        driver.get(url)
    except TimeoutException:
        pass
    return wait_download(directory=directory, before=before, timeout=timeout, min_size=min_size)


_BLOB_DOWNLOAD_JS = r"""
const url = arguments[0], name = arguments[1], cb = arguments[arguments.length - 1];
fetch(url)
  .then(r => {
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.blob();
  })
  .then(blob => {
    const a = document.createElement('a');
    const href = URL.createObjectURL(blob);
    a.href = href;
    a.download = name;
    a.style.display = 'none';
    (document.body || document.documentElement).appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(href); a.remove(); }, 60000);
    cb({size: blob.size, type: blob.type});
  })
  .catch(e => cb({error: String(e)}));
"""


def _close_file_tabs(driver, before_handles):
    try:
        orig = driver.current_window_handle
        handles = list(driver.window_handles)
    except WebDriverException:
        return
    for handle in set(handles) - set(before_handles):
        try:
            driver.switch_to.window(handle)
            if (driver.current_url or "").startswith("file:"):
                driver.close()
        except WebDriverException:
            pass
    try:
        if orig in driver.window_handles:
            driver.switch_to.window(orig)
    except WebDriverException:
        pass


def download_blob_url(driver, url, filename=None, directory=None, timeout=120, min_size=1):
    """Fetch url as a blob in the loaded page, save it via Firefox's download flow, and return the path.

    Never navigates, unlike download_url. The response must be readable by fetch (same-origin or
    CORS-allowed); `directory` is the folder to watch. Closes any file: tab Firefox opened and restores
    the original tab.
    """
    directory = _download_dir(directory)
    before = download_names(directory)
    handles_before = list(driver.window_handles)
    # Firefox plays media urls inline instead of downloading them, and a cross-origin download attribute is
    # ignored. A temporary same-origin blob link carries the download, while the page's fetch keeps its
    # cookies and Referer. The default filename comes from the url path.
    name = os.path.basename(str(filename)) if filename else os.path.basename(unquote(urlsplit(url).path))
    name = name or "download.bin"
    try:
        # Raise the HTTP read timeout with the script timeout so a slow multi-GB blob does not hit
        # Selenium's 120s read limit.
        with script_timeout(driver, timeout):
            reply = driver.execute_async_script(_BLOB_DOWNLOAD_JS, url, name)
        if not isinstance(reply, dict) or reply.get("error"):
            detail = reply.get("error") if isinstance(reply, dict) else reply
            raise RuntimeError("download_blob_url: %s: %s" % (url, detail))
        return wait_download(directory=directory, before=before, timeout=timeout, min_size=min_size)
    finally:
        _close_file_tabs(driver, handles_before)
