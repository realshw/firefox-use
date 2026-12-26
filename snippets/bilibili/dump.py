"""Dump a bilibili favourite account, fill in video metadata, and verify a reorg."""

import json
import os
import tempfile
import time
from collections import Counter, defaultdict

exec(open("snippets/common/output.py").read())
exec(open("snippets/bilibili/api.py").read())

BILIBILI_DEFAULT_OUT = os.path.join(tempfile.gettempdir(), 'bili_all_media.json')


def bilibili_dump_all(driver, out_path=None):
    """{folder: {id, count, medias: [...]}} for the whole account, written to <tempdir>/bili_all_media.json.

    Dead entries are printed; the title is the check, not an empty upper.name.
    """
    # The whole account in one call; every reshuffle starts from this. The extra fields are what deciding
    # "what is this video" needs; for tags as well, hand a slice of this to bilibili_fetch_video_meta. Dead
    # entries stay behind under a fixed title; bilibili_remove_from_folder takes them out. An upper may be
    # missing for other reasons too.
    out_path = out_path or BILIBILI_DEFAULT_OUT
    out, dead, seen = {}, [], defaultdict(list)
    for f in bilibili_read_fav_folders(driver):
        medias = []
        for m in bilibili_read_folder_medias(driver, f['id']):
            upper = (m.get('upper') or {}).get('name') or ''
            medias.append({
                'id': m['id'],
                'type': m.get('type'),
                'bvid': m.get('bvid'),
                'title': m['title'],
                'upper': upper,
                'intro': (m.get('intro') or '')[:200],
                'duration': m.get('duration'),
                'fav_time': m.get('fav_time'),
                'ctime': m.get('ctime'),
            })
            seen[m['id']].append(f['title'])
            if m.get('type') == 2 and (not upper or m['title'].strip() == '已失效视频'):
                dead.append((f['title'], m['id'], m.get('type'), m['title']))
        out[f['title']] = {'id': f['id'], 'count': f['media_count'], 'medias': medias}
        print(pad(f['title'], 14), '%3d' % len(medias))
    save_json(out, out_path)
    total = sum(len(v['medias']) for v in out.values())
    dups = {a: ns for a, ns in seen.items() if len(ns) > 1}
    print('---')
    print('TOTAL', total, '| unique', len(seen), '| dup', len(dups), '->', out_path)
    for a, ns in dups.items():
        print('DUP', a, '|', ' + '.join(ns))
    for row in dead:
        print('DEAD', row)
    return out


def bilibili_fetch_video_meta(driver, vids, out_path=None):
    """The same list with tname/desc/tags filled in; each entry needs 'avid' and gets its 'bvid' resolved.

    Missing or empty bvids are looked up.
    """
    # Tags are the deciding signal when reshuffling; tname can be empty, and a title alone can point at the
    # wrong folder. API: GET /x/web-interface/view?aid=, GET /x/tag/archive/tags?bvid=
    for i, m in enumerate(vids):
        aid = m['avid']
        if not m.get('bvid'):
            m['bvid'] = (bilibili_get_api(driver, '/x/web-interface/view', aid=aid).get('data') or {}).get('bvid') or ''
            time.sleep(0.4)
        d = bilibili_get_api(driver, '/x/web-interface/view', aid=aid).get('data') or {}
        m['tname'] = d.get('tname')
        m['desc'] = (d.get('desc') or '')[:150]
        tags = []
        if m['bvid']:
            tags = (bilibili_get_api(driver, '/x/tag/archive/tags', bvid=m['bvid']).get('data') or [])
        m['tags'] = [t['tag_name'] for t in tags][:8]
        print('meta %d/%d' % (i + 1, len(vids)), m['bvid'], '|', ','.join(m['tags'][:6]))
        time.sleep(0.5)
    if out_path:
        save_json(vids, out_path)
    return vids


def bilibili_verify_ids(driver, baseline):
    """{'ok','lost','new','dup','folders','where'} after printing the per-folder table; a move batch's verdict.

    Compares by folder id from bilibili_read_folder_ids; a dup predating the baseline does not fail it.
    """
    # Cheap sibling of bilibili_verify_reorg: one request per folder, and keeps answering when
    # resource/list is blocked. `where` names each lost or new avid's folder. `new` can fire on a clean
    # reorg (ids lists an entry resource/list hides).
    if isinstance(baseline, str):
        baseline = json.load(open(baseline))
    # The ids endpoint never lists PGC type 24; filter the baseline side to type 2 as well, or a folder
    # holding one reads short on every run.
    before = {v['id']: (k, [m['id'] for m in v['medias'] if m.get('type') == 2]) for k, v in baseline.items()}
    now = {}
    for f in bilibili_read_fav_folders(driver):
        now[f['id']] = (f['title'], [m['id'] for m in bilibili_read_folder_ids(driver, f['id'])])
    before_flat = [a for _, ids in before.values() for a in ids]
    before_ids = set(before_flat)
    now_flat = [a for _, ids in now.values() for a in ids]
    now_ids = set(now_flat)
    lost = sorted(before_ids - now_ids)
    new = sorted(now_ids - before_ids)
    dup = [a for a, n in Counter(now_flat).items() if n > 1]
    before_dup = {a for a, n in Counter(before_flat).items() if n > 1}
    # The folder each lost or new avid sits in, answered here. Pulling ids exists to act on the verdict;
    # a caller left to find the folder itself pays for those requests over again.
    where = {
        'lost': {
            a: [t for t, ids in before.values() if a in ids]
            for a in lost
        },
        'new': {
            a: [t for t, ids in now.values() if a in ids]
            for a in new
        },
    }
    print('%-14s %6s %6s %5s %5s' % ('folder', 'before', 'after', '+in', '-out'))
    folders = {}
    # Biggest folder first; a wrong move shows up there, and the table is read from the top.
    for mid in sorted(set(before) | set(now), key=lambda m: -len((now.get(m) or before.get(m))[1])):
        title = (now.get(mid) or before.get(mid))[0]
        b = set((before.get(mid) or (None, []))[1])
        a = set((now.get(mid) or (None, []))[1])
        mark = '' if mid in before and mid in now else ('  NEW' if mid not in before else '  GONE')
        print(pad(title, 14), '%6d %6d %5d %5d%s' % (len(b), len(a), len(a - b), len(b - a), mark))
        folders[title] = {'before': len(b), 'after': len(a), 'in': len(a - b), 'out': len(b - a)}
    for a in lost:
        print('LOST', a, '|', ', '.join(where['lost'][a]) or '?')
    if new:
        print('NEW ITEMS', len(new), '- favourited since the baseline, or an entry resource/list hides')
        for a in new:
            print('    ', a, '|', ', '.join(where['new'][a]) or '?')
    if dup:
        print('DUP', dup)
    ok = not lost and all(a in before_dup for a in dup)
    print('TOTAL', len(now_flat), '| unique', len(now_ids), '| lost', len(lost), '| new', len(new), '| dup', len(dup))
    print('VERIFY:', 'ALL GOOD' if ok else 'CHECK NEEDED')
    return {'ok': ok, 'lost': lost, 'new': new, 'dup': dup, 'folders': folders, 'where': where}


def bilibili_verify_reorg(driver, baseline, out_path=None):
    """{'ok','lost','new','dup','folders'} after printing the before/after table.

    baseline is a previous bilibili_dump_all dict or its JSON path.
    """
    # Re-dumps the account and compares by folder id; ids survive renames, so a renamed folder is not
    # reported as one folder emptied and another filled. lost is an avid now in no folder at all (the only
    # real failure); new is favourited since the baseline, not a failure; dup is the same avid twice in one
    # folder. It speaks for the whole account, so a plan's targets need no separate check.
    if isinstance(baseline, str):
        baseline = json.load(open(baseline))
    after = bilibili_dump_all(driver, out_path or os.path.join(tempfile.gettempdir(), 'bili_reorg_after.json'))
    before = {v['id']: (k, [m['id'] for m in v['medias']]) for k, v in baseline.items()}
    now = {v['id']: (k, [m['id'] for m in v['medias']]) for k, v in after.items()}

    before_ids = {a for _, ids in before.values() for a in ids}
    now_flat = [a for _, ids in now.values() for a in ids]
    now_ids = set(now_flat)
    lost = sorted(before_ids - now_ids)
    new = sorted(now_ids - before_ids)
    dup = [a for a, n in Counter(now_flat).items() if n > 1]
    before_dup = {a for a, n in Counter(a for _, ids in before.values() for a in ids).items() if n > 1}

    print('---')
    print('%-16s %6s %6s %5s %5s' % ('folder', 'before', 'after', '+in', '-out'))
    for mid in sorted(set(before) | set(now), key=lambda m: (now.get(m) or before.get(m))[0]):
        title = (now.get(mid) or before.get(mid))[0]
        b = set((before.get(mid) or (None, []))[1])
        a = set((now.get(mid) or (None, []))[1])
        print(pad(title, 16), '%6d %6d %5d %5d' % (len(b), len(a), len(a - b), len(b - a)))
    for mid, (title, _) in before.items():
        if mid not in now:
            print('GONE: folder %s (%s) no longer exists' % (title, mid))
    for mid, (title, ids) in now.items():
        if mid not in before:
            print('NEW FOLDER: %s (%s) with %d items' % (title, mid, len(ids)))
    if lost:
        titles = {m['id']: m['title'] for v in baseline.values() for m in v['medias']}
        for a in lost:
            print('LOST', a, '|', titles.get(a, '?'))
    if new:
        print('NEW ITEMS', len(new), '- favourited after the baseline')
    if dup:
        print('DUP', dup)
    # Duplicates already in the baseline predate this reorg; they do not fail it.
    ok = not lost and all(a in before_dup for a in dup)
    print('TOTAL', len(now_flat), '| unique', len(now_ids), '| lost', len(lost), '| new', len(new), '| dup', len(dup))
    print('REORG:', 'ALL GOOD' if ok else 'CHECK NEEDED')
    return {
        'ok': ok,
        'lost': lost,
        'new': new,
        'dup': dup,
        'folders': {
            (now.get(m) or before.get(m))[0]: {
                'before': len(set((before.get(m) or (None, []))[1])),
                'after': len(set((now.get(m) or (None, []))[1]))
            }
            for m in set(before) | set(now)
        }
    }
