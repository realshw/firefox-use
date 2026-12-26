"""Read the bilibili account's identity, folders, 默认收藏夹 inbox and search results."""

import os
import tempfile
import time
import urllib.parse

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/output.py").read())
exec(open("snippets/bilibili/api.py").read())


def bilibili_read_user_info(driver):
    """Print the DedeUserID cookie only; this is the account the shared browser is logged in as."""
    c = driver.get_cookie('DedeUserID')
    print('USER:', c['value'] if c else 'NOT LOGGED IN')


BILIBILI_OUT_PATH = os.path.join(tempfile.gettempdir(), 'bili_folders.json')


def bilibili_list_folders(driver):
    """Print one line per folder and write the same rows to <tempdir>/bili_folders.json; return the rows."""
    summary = [{
        'id': f['id'],
        'title': f['title'],
        'count': f['media_count'],
        'attr': f['attr']
    } for f in bilibili_read_fav_folders(driver)]
    save_json({
        'uid': bilibili_get_uid(driver),
        'folders': summary
    },
              BILIBILI_OUT_PATH,
              note='%d folders' % len(summary))
    for f in summary:
        print(f['id'], f['title'], f['count'], 'attr=%d' % f['attr'])
    return summary


def bilibili_find_inbox(driver):
    """The 默认收藏夹 row ({id, title, media_count, attr}); match by title, else list-all's first row."""
    rows = bilibili_read_fav_folders(driver)
    for f in rows:
        if f['title'] == '默认收藏夹':
            return f
    if rows:
        return rows[0]
    raise RuntimeError('the account has no favourite folders at all')


def _bilibili_view(driver, aid):
    try:
        j = bilibili_get_api(driver, '/x/web-interface/view', aid=aid)
    except RuntimeError:
        return {}
    return j.get('data') or {} if j.get('code') == 0 else {}


def bilibili_read_inbox(driver, with_tags=True, sleep=0.3, out_path=None):
    """[{id, type, bvid, title, upper, intro, tname, tags, duration, pubdate, fav}, ...] for the inbox.

    with_tags=False skips the per-entry tag request; an empty inbox returns [].
    """
    # /x/v3/fav/resource/list is what the site itself uses, and it is the first thing bilibili 412s under
    # load; the ids route carries the list and view carries what each entry is. Tags come from
    # /x/tag/archive/tags and are what an ambiguous title usually needs.
    inbox = bilibili_find_inbox(driver)
    out = []
    for e in bilibili_read_folder_ids(driver, inbox['id']):
        aid = e['id']
        v = _bilibili_view(driver, aid)
        tags = []
        if with_tags and v:
            try:
                tags = [
                    t['tag_name'] for t in (bilibili_get_api(driver, '/x/tag/archive/tags', aid=aid).get('data') or [])
                ]
            except RuntimeError:
                tags = []
        out.append({
            'id': aid,
            'type': e.get('type'),
            'bvid': e.get('bv_id') or v.get('bvid'),
            'title': v.get('title') or e.get('title') or '',
            'upper': (v.get('owner') or {}).get('name') or '',
            'intro': (v.get('desc') or '')[:160],
            'tname': v.get('tname') or '',
            'tags': tags,
            'duration': v.get('duration'),
            'pubdate': v.get('pubdate'),
            'fav': inbox['id'],
        })
        print(pad(out[-1]['title'], 26), '|', out[-1]['upper'][:12], '|', ' '.join(tags[:4]))
        time.sleep(sleep)
    if not out:
        print('INBOX empty (%s %d)' % (inbox['title'], inbox['media_count']))
    if out_path:
        print('---')
        save_json(out, out_path, note='%d entries' % len(out))
    return out


def bilibili_print_folders(driver, width=26):
    """Each of the account's folders as "id title count"; the menu a plan's target names come from."""
    rows = bilibili_read_fav_folders(driver)
    for f in rows:
        print(f['id'], pad(f['title'], width), f['media_count'])
    return rows


def bilibili_search_links(driver, keyword, limit=40, timeout=30):
    """Candidate links for the keyword results page, each with text, surrounding ctx and a pgc flag.

    Navigates the bilibili tab there first; pgc marks PGC entries (official, playable).
    """
    # The results SPA hydrates its cards gradually; wait until the link set stops growing rather than
    # sleeping.
    goto(driver, 'https://search.bilibili.com/all?keyword=' + urllib.parse.quote(keyword))
    js = r"""
    const out = [], seen = new Set();
    for (const a of document.querySelectorAll('a')) {
      const h = (a.href || '').split(/[?#]/)[0];
      if (!/\/(bangumi\/play|bangumi\/media|video\/BV)/.test(h)) continue;
      if (seen.has(h)) continue;
      seen.add(h);
      let ctx = '', el = a;
      for (let i = 0; i < 6 && el; i++) {
        el = el.parentElement;
        if (el && (el.innerText || '').length > 60) { ctx = el.innerText; break; }
      }
      out.push({href: h,
                text: (a.innerText || a.getAttribute('title') || '').trim().replace(/\s+/g, ' ').slice(0, 120),
                ctx: (ctx || '').trim().replace(/\s+/g, ' ').slice(0, 200),
                pgc: /\/(bangumi\/play|bangumi\/media)/.test(h)});
    }
    return out;
    """
    noresults_js = "return /没有找到|未找到|找不到相关|暂无相关|无搜索结果/i.test(document.body.innerText || '');"
    links, _ = wait_value(lambda: driver.execute_script(js) or ("noresults"
                                                                if driver.execute_script(noresults_js) else None),
                          timeout=timeout,
                          tick=1.0,
                          stable_ticks=2)
    if links == "noresults":
        return []
    return (links or [])[:limit]
