"""Read the official WeChat for Linux download page and its release notes."""

import re

from selenium.webdriver.common.by import By

WEIXIN_LINUX_URL = "https://linux.weixin.qq.com/"
WEIXIN_LINUX_NOTES_URL = "https://weixin.qq.com/updates/linux/%s"
WEIXIN_LINUX_CDN = "dldir1v6.qq.com/weixin/Universal/Linux/"


def _weixin_open(driver, url, timeout=25):
    # The common helpers are optional on purpose; this file loads standalone as often as beside snippets/common/*
    if "goto" in globals():
        goto(driver, url)
    else:
        driver.get(url)
    if "wait_js" in globals():
        wait_js(driver, "document.body && document.body.innerText.length > 200", timeout=timeout)
    return driver.current_url


def weixin_open_linux_page(driver):
    """Load linux.weixin.qq.com and return the version the page advertises.

    The string is the release series, not the build. Waits for package links to mount.
    """
    # The page mounts before its links do; wait on a[href*=WeChatLinux], not on body text. The version node
    # lands first and would let a caller read a page that has no package urls yet.
    _weixin_open(driver, WEIXIN_LINUX_URL)
    if "wait_js" in globals():
        wait_js(driver, "document.querySelectorAll('a[href*=\"WeChatLinux\"]').length >= 5", timeout=25)
    return driver.find_element(By.CSS_SELECTOR, ".main-section__bd-version").text.strip()


def weixin_download_packages(driver):
    """The official package links on the page as [{arch, format, url}], one per file."""
    # Architecture comes from the file name, never from the section heading; the headings are localized and
    # their leaves are icon nodes. Format is the extension, and not every arch ships every format. The urls
    # are versionless; an older build cannot be read from this page.
    rows = driver.execute_script("""
    return [...document.querySelectorAll('a[href*="WeChatLinux"]')].map(a => a.href);
    """)
    out = []
    for url in rows:
        name = url.rsplit("/", 1)[-1]
        arch = re.sub(r"^WeChatLinux_|\.(deb|rpm|AppImage)$", "", name)
        fmt = name.rsplit(".", 1)[-1]
        out.append({"arch": arch, "format": fmt, "url": url})
    return out


def weixin_release_notes(driver, version):
    """Read the official release-notes page for `version` as {version, date, notes}, or None when 404.

    URL uses digits only; None is decided by the url plus the version in the heading.
    """
    # The url drops the dots (<version> -> /updates/linux/<digits>), which is the only way in; the platform
    # log at /updates?platform=linux lists each version as a link-less div, so build the href here. A
    # version without a page answers 404 with a redirect to the weixin.qq.com homepage, whose own news list
    # also says "全新发布". The None test is the url plus the version in the heading, never that phrase
    # alone.
    digits = version.replace(".", "")
    url = WEIXIN_LINUX_NOTES_URL % digits
    _weixin_open(driver, url)
    body = driver.find_element(By.TAG_NAME, "body").text
    if "/updates/linux/" not in driver.current_url:
        return None
    if not re.search(r"微信\s*%s\s*for Linux" % re.escape(version), body):
        return None
    date = None
    m = re.search(r"发布日期：\s*(\d{4}-\d{2}-\d{2})", body)
    if m:
        date = m.group(1)
    notes = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("- "):
            notes.append(line[2:])
    return {"version": version, "date": date, "notes": notes}
