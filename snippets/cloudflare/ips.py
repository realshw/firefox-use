"""Read Cloudflare's published IPv4 and IPv6 edge ranges."""

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/page_sections.py").read())

CLOUDFLARE_IPS_V4_URL = "https://www.cloudflare.com/ips-v4/"
CLOUDFLARE_IPS_V6_URL = "https://www.cloudflare.com/ips-v6/"


def cloudflare_ips_url(version=4):
    """Return Cloudflare's published range-list URL for IP version 4 or 6; other versions raise ValueError."""
    if version == 4:
        return CLOUDFLARE_IPS_V4_URL
    if version == 6:
        return CLOUDFLARE_IPS_V6_URL
    raise ValueError("cloudflare_ips_url: version must be 4 or 6, got %r" % (version, ))


def cloudflare_list_ips(driver, version=4, timeout=30):
    """Return Cloudflare's current edge CIDR ranges for IP version 4 or 6 as a list of strings.

    Read live; blank lines and comments are dropped. Raises RuntimeError when the page fails or has no
    ranges.
    """
    url = cloudflare_ips_url(version)
    if not goto(driver, url, timeout=timeout):
        raise RuntimeError("cloudflare_list_ips: page did not load at " + driver.current_url)
    # Both URLs are plain text with one CIDR per line and a trailing slash; read them live because
    # Cloudflare changes the list over time instead of hardcoding ranges.
    rows = [
        line.strip() for line in page_text(driver).splitlines() if line.strip() and not line.strip().startswith("#")
    ]
    if not rows:
        raise RuntimeError("cloudflare_list_ips: no ranges at " + driver.current_url)
    print("CLOUDFLARE: %d IPv%d ranges" % (len(rows), version))
    return rows
