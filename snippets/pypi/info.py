"""Load a PyPI package page and return its JSON info dict."""

from urllib.parse import quote

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/fetch.py").read())


def pypi_package_info(driver, name, timeout=30):
    """Return PyPI's `info` dict for package `name` after loading its project page."""
    # The JSON endpoint is fetched same-origin from the pypi.org project page; a missing package raises
    # RuntimeError from the HTTP 404.
    goto(driver, "https://pypi.org/project/%s/" % quote(name), timeout=timeout)
    data = fetch_json(driver, "/pypi/%s/json" % quote(name), timeout=timeout)
    info = data.get('info')
    if not isinstance(info, dict):
        raise RuntimeError("pypi_package_info: no info object for %s" % name)
    print("PYPI: %s %s" % (info.get('name', name), info.get('version', '?')))
    return info
