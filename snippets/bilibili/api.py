"""Talk to bilibili's favourite APIs as the logged-in account."""

import json
import time

BILIBILI_GET_JS = """
// credentials:'include' is the whole authentication; the cookies of the logged-in tab ride along. The reply
// travels as {http_status, text}; parsing JSON inside JS would hide a 412 HTML challenge behind a
// SyntaxError instead of reporting the status that says why the API refused.
var url = arguments[0], cb = arguments[arguments.length - 1];
fetch(url, {credentials: 'include'})
  .then(r => r.text().then(t => cb(JSON.stringify({http_status: r.status, text: t}))))
  .catch(e => cb('ERR:' + e));
"""

BILIBILI_POST_JS = """
// Form-encoded, not JSON; every api.bilibili.com write takes application/x-www-form-urlencoded with csrf
// in the body. The reply travels as {http_status, text} for the same reason as BILIBILI_GET_JS.
var url = arguments[0], params = arguments[1], cb = arguments[arguments.length - 1];
var fd = new URLSearchParams(params);
fetch(url, {method: 'POST', credentials: 'include',
  headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body: fd.toString()})
  .then(r => r.text().then(t => cb(JSON.stringify({http_status: r.status, text: t}))))
  .catch(e => cb('ERR:' + e));
"""

BILIBILI_BASE = 'https://api.bilibili.com'
BILIBILI_PAGE_SLEEP = 0.6


def _bilibili_parse_reply(res, what):
    if not isinstance(res, str) or not res.startswith('{'):
        raise RuntimeError('%s: %s' % (what, res))
    reply = json.loads(res)
    if 'http_status' in reply and 'text' in reply:
        status, text = reply['http_status'], reply['text'] or ''
        sample = ' '.join(text.split())[:200]
        if not 200 <= int(status) < 300:
            raise RuntimeError('%s: HTTP %s: %s' % (what, status, sample))
        try:
            return json.loads(text)
        except ValueError:
            raise RuntimeError('%s: HTTP %s non-JSON: %s' % (what, status, sample))
    return reply


def bilibili_get_uid(driver):
    """The logged-in uid, straight out of the DedeUserID cookie.

    Requires a loaded bilibili tab; raises TypeError when the cookie is absent.
    """
    return driver.get_cookie('DedeUserID')['value']


def bilibili_get_csrf(driver):
    """The bili_jct cookie; a write has to send it as csrf."""
    return driver.get_cookie('bili_jct')['value']


def bilibili_get_api(driver, path, **params):
    """GET an api.bilibili.com path as the logged-in user; params go into the query string.

    Auth is fetch(..., {credentials: 'include'}) from a loaded bilibili.com tab.
    """
    # A fresh about:blank tab carries neither the cookies nor the origin. goto() picks the tab and loads a
    # url; a call made on its own still needs that page loaded first.
    url = BILIBILI_BASE + path
    if params:
        url += '?' + '&'.join('%s=%s' % (k, v) for k, v in params.items())
    return _bilibili_parse_reply(driver.execute_async_script(BILIBILI_GET_JS, url), path)


def bilibili_post_api(driver, path, params):
    """POST a form body to api.bilibili.com, with csrf filled in from the cookie.

    The csrf is bili_jct, read off the same tab the fetch rides.
    """
    params = dict(params)
    params['csrf'] = bilibili_get_csrf(driver)
    return _bilibili_parse_reply(driver.execute_async_script(BILIBILI_POST_JS, BILIBILI_BASE + path, params), path)


def bilibili_read_fav_folders(driver):
    """The account's own folders in list-all's shape (id, title, media_count, attr).

    attr bit 0 is the privacy flag; the default folder is the first row.
    """
    # GET /x/v3/fav/folder/created/list-all?up_mid=<uid>. attr is not a marker for 默认收藏夹; private
    # accounts have it set on every folder, the default one included. Its title is the check that survives
    # a rename.
    data = bilibili_get_api(driver, '/x/v3/fav/folder/created/list-all',
                            up_mid=bilibili_get_uid(driver)).get('data') or {}
    return data.get('list') or []


def bilibili_read_folder_ids(driver, media_id):
    """One folder's entries as [{id, type}] from /x/v3/fav/resource/ids."""
    # No paging; cheap enough to re-pull the whole account for a verify. Two traps: a PGC type-24 entry is
    # never in this list, and an entry hidden from resource/list still appears here while counting in
    # media_count (view answers code 62012 and resource/infos answers data []), so find and remove it
    # through this list. A dead favourite titled 已失效视频 stays in both lists and resource/infos still
    # returns its metadata. Its real use is a verify that still answers when resource/list is blocked;
    # this route is separate and need not wait on it.
    return bilibili_get_api(driver, '/x/v3/fav/resource/ids', media_id=media_id).get('data') or []


def bilibili_read_resource_infos(driver, entries):
    """Resource records from /x/v3/fav/resource/infos for entries given as ints, 'id:type' or [id, type].

    A dead favourite still answers with its metadata here even though /x/web-interface/view returns -404;
    an entry hidden from resource/list answers an empty list here but is present in bilibili_read_folder_ids.
    """
    # resources takes comma-separated <avid>:<type>; type 2 is video, 24 is PGC. The endpoint is the way to
    # read a 已失效视频 entry whose view metadata is gone.
    resources = []
    for item in entries:
        if isinstance(item, (tuple, list)):
            avid, rtype = int(item[0]), int(item[1]) if len(item) > 1 else 2
        elif isinstance(item, str):
            parts = item.split(':')
            avid, rtype = int(parts[0]), int(parts[1]) if len(parts) > 1 else 2
        else:
            avid, rtype = int(item), 2
        resources.append('%d:%d' % (avid, rtype))
    return bilibili_get_api(driver, '/x/v3/fav/resource/infos', resources=','.join(resources)).get('data') or []


def bilibili_read_folder_medias(driver, media_id, sleep=BILIBILI_PAGE_SLEEP, order='mtime'):
    """Every media entry of one folder, page by page; has_more is the stop condition and ps the page size.

    Media type 2 is video and 24 is PGC 番剧/film; a move or delete needs the real type.
    """
    # GET /x/v3/fav/resource/list?media_id=&pn=&ps=<page size>: page until has_more, never until a short
    # page.
    out, pn = [], 1
    while True:
        data = bilibili_get_api(driver,
                                '/x/v3/fav/resource/list',
                                media_id=media_id,
                                pn=pn,
                                ps=20,
                                platform='web',
                                order=order,
                                type=0,
                                tid=0).get('data') or {}
        out.extend(data.get('medias') or [])
        if not data.get('has_more'):
            return out
        pn += 1
        time.sleep(sleep)
