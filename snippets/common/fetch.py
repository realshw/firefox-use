"""Fetch same-origin or CORS-allowed text, status, JSON and bytes from a loaded page without navigating."""

import base64
import binascii
import json

exec(open("snippets/common/session.py").read())

_FETCH_JS = r"""
const url = arguments[0], opts = arguments[1] || {}, cb = arguments[arguments.length - 1];
fetch(url, Object.assign({credentials: 'same-origin'}, opts))
  .then(r => r.text().then(t => cb({status: r.status, body: t})))
  .catch(e => cb({error: String(e)}));
"""

_FETCH_BYTES_JS = r"""
const url = arguments[0], opts = arguments[1] || {}, cb = arguments[arguments.length - 1];
fetch(url, Object.assign({credentials: 'same-origin'}, opts))
  .then(r => {
    if (!r.ok) {
      return r.text().then(t => cb({error: 'HTTP ' + r.status + ': ' + (t || '').slice(0, 300)}));
    }
    return r.blob().then(blob => {
      const fr = new FileReader();
      fr.onload = () => cb({size: blob.size, b64: fr.result.split(',')[1]});
      fr.onerror = () => cb({error: 'FileReader error'});
      fr.readAsDataURL(blob);
    });
  })
  .catch(e => cb({error: String(e)}));
"""


def _fetch_reply(driver, url, timeout=60, opts=None):
    with script_timeout(driver, timeout):
        reply = driver.execute_async_script(_FETCH_JS, url, opts or {})
    if not isinstance(reply, dict) or reply.get('error'):
        raise RuntimeError("%s: %s" % (url, reply.get('error') if isinstance(reply, dict) else reply))
    return reply


def fetch_text(driver, url, timeout=60, opts=None):
    """GET url as text from a tab allowed by same-origin or CORS policy; return the body.

    Raises RuntimeError on non-2xx or fetch failure, including a wrong host. opts merges into fetch's
    options, such as method or headers.
    """
    reply = _fetch_reply(driver, url, timeout=timeout, opts=opts)
    try:
        status = int(reply.get('status', 0))
    except (TypeError, ValueError):
        status = 0
    if not 200 <= status < 300:
        raise RuntimeError("%s: HTTP %s: %s" % (url, status, (reply.get('body') or '')[:300]))
    return reply.get('body', '')


def fetch_status(driver, url, timeout=60, opts=None):
    """GET url and return its HTTP status code, including non-2xx, without raising on the response.

    Uses fetch_text's same-origin/CORS rules; only a fetch or network failure raises RuntimeError.
    """
    reply = _fetch_reply(driver, url, timeout=timeout, opts=opts)
    try:
        return int(reply.get('status', 0))
    except (TypeError, ValueError):
        return 0


def fetch_json(driver, url, timeout=60, opts=None):
    """GET url as parsed JSON from a tab allowed by same-origin or CORS policy; return the value.

    Raises RuntimeError on HTTP or fetch failure; malformed JSON raises ValueError.
    """
    return json.loads(fetch_text(driver, url, timeout=timeout, opts=opts))


def fetch_bytes(driver, url, timeout=60, opts=None):
    """GET url as bytes from a tab allowed by same-origin or CORS policy; return the payload.

    Raises RuntimeError on HTTP/fetch failure, bad base64, or a size mismatch. Cross-origin redirects turn
    fetch into a NetworkError; use download_url for those.
    """
    with script_timeout(driver, timeout):
        reply = driver.execute_async_script(_FETCH_BYTES_JS, url, opts or {})
    if not isinstance(reply, dict) or reply.get('error'):
        raise RuntimeError("%s: %s" % (url, reply.get('error') if isinstance(reply, dict) else reply))
    # execute_async_script cannot hand back a Blob, so bytes are base64'd in-page. Check the decoded length
    # against the blob so a truncated FileReader result raises instead of saving a broken file.
    try:
        data = base64.b64decode(reply.get('b64') or '', validate=True)
    except (TypeError, ValueError, binascii.Error) as exc:
        raise RuntimeError("%s: invalid base64 reply: %s" % (url, exc))
    size = reply.get('size')
    if size is not None and len(data) != size:
        raise RuntimeError("%s: got %d bytes, expected %d" % (url, len(data), size))
    return data
