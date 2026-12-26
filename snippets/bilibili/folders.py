"""Create, rename, merge, delete and fill bilibili favourite folders."""

import json
import time

exec(open("snippets/bilibili/api.py").read())
exec(open("snippets/common/output.py").read())
exec(open("snippets/common/wait.py").read())


def bilibili_read_folder_list(driver):
    """The account's own folders as list-all reports them; the settled attr, not the add response."""
    return bilibili_read_fav_folders(driver)


def bilibili_folder_map(driver):
    """{title: media_id} for the account's folders; a lookup table for plans that name their targets."""
    return {f['title']: f['id'] for f in bilibili_read_folder_list(driver)}


def bilibili_delete_folders(driver, media_ids):
    """POST /x/v3/fav/folder/del; accepts a single int, a comma-separated string, or an iterable of ints.

    默认收藏夹 cannot be deleted, and neither can any folder that still holds entries.
    """
    if isinstance(media_ids, int):
        media_ids = str(media_ids)
    elif not isinstance(media_ids, str):
        media_ids = ','.join(str(m) for m in media_ids)
    return bilibili_post_api(driver, '/x/v3/fav/folder/del', {'media_ids': media_ids})


def bilibili_create_folder(driver, title, intro='', privacy=1):
    """The settled or created folder, None when the add fails; prints CREATED with the settled attr.

    privacy sets bit 0 of attr; the value is read back from list-all because add returns it unsettled.
    """
    j = bilibili_post_api(driver, '/x/v3/fav/folder/add', {
        'title': title,
        'intro': intro,
        'privacy': str(privacy),
        'cover': ''
    })
    if j.get('code') != 0:
        print('CREATE_FAILED:', j.get('code'), j.get('message'))
        return None
    time.sleep(1.5)
    created = (j.get('data') or {})
    settled = next((f for f in bilibili_read_folder_list(driver) if f['id'] == created.get('id')), None)
    print('CREATED: %s id=%s attr=%s (privacy=%d)' % (title, created.get('id'), (settled or {}).get('attr'), privacy))
    return settled or created


def bilibili_ensure_folders(driver, titles, privacy=1):
    """{title: media_id} after creating any missing folder; existing folders are kept as they are.

    `privacy` applies only to folders this call creates.
    """
    # The map is re-read after each create because add returns attr unsettled; 默认收藏夹 already exists and
    # is never created.
    folders = bilibili_folder_map(driver)
    for title in titles:
        if title in folders:
            print('EXISTS:', title, folders[title])
            continue
        created = bilibili_create_folder(driver, title, privacy=privacy)
        folders = bilibili_folder_map(driver)
        print('ENSURE:', title, folders.get(title), 'created' if created else 'failed')
    return folders


def bilibili_read_folder_info(driver, media_id):
    """data.info for one folder."""
    return (bilibili_get_api(driver, '/x/v3/fav/resource/list', media_id=media_id, pn=1, ps=1,
                             platform='web').get('data') or {}).get('info') or {}


def bilibili_read_first_cover(driver, media_id):
    """Cover URL of the folder's first video; the obvious thing to put on the folder itself."""
    medias = (bilibili_get_api(
        driver, '/x/v3/fav/resource/list', media_id=media_id, pn=1, ps=1, platform='web', order='mtime', type=0,
        tid=0).get('data') or {}).get('medias') or []
    return (medias[0].get('cover') or '') if medias else ''


def bilibili_rename_folder(driver, media_id, title=None, intro=None, privacy=None, cover=None):
    """Edit a folder, keeping title / intro / privacy / cover unless told otherwise.

    edit overwrites every field it is given and cover='' wipes it; unset args come from folder info.
    """
    # bilibili_read_folder_info is used because list-all lacks intro. 默认收藏夹 cannot be renamed or
    # deleted.
    info = bilibili_read_folder_info(driver, media_id)
    if not info:
        print('RENAME_FAILED: no such folder', media_id)
        return False
    if title is None:
        title = info.get('title')
    if intro is None:
        intro = info.get('intro') or ''
    if privacy is None:
        # bit 0 is the privacy flag itself; this keeps a private folder private instead of publishing it.
        privacy = 1 if int(info.get('attr') or 0) & 1 else 0
    if cover is None:
        cover = info.get('cover') or ''
    j = bilibili_post_api(driver, '/x/v3/fav/folder/edit', {
        'media_id': str(media_id),
        'title': title,
        'intro': intro,
        'privacy': str(privacy),
        'cover': cover
    })
    ok = j.get('code') == 0
    if ok:
        print('EDITED: %s | intro=%r | cover=%s' % (title, intro, 'set' if cover else 'empty'))
    else:
        print('RENAME_FAILED: %s (%s)' % (info.get('title'), j.get('message')))
    return ok


def bilibili_rename_folders(driver, renames):
    """[{'mid','title','intro','changed','ok'}] after applying batch title/intro edits; unchanged entries skip the API.

    renames is an iterable of dicts with 'mid' and optional 'title'/'intro', or (mid, title) pairs.
    """
    # The existing values are read before editing so a folder whose requested fields already match is not
    # edited; title-only entries use list-all, and intro checks read the folder info only when needed. A
    # missing folder is reported ok False. bilibili_rename_folder preserves cover and privacy, and 默认收藏夹
    # rejects edits, so a failed call leaves ok False.
    rows = []
    folders = {f['id']: f for f in bilibili_read_folder_list(driver)}
    for spec in renames:
        if isinstance(spec, (tuple, list)):
            spec = {'mid': spec[0], 'title': spec[1] if len(spec) > 1 else None}
        mid = int(spec['mid'])
        title = spec.get('title')
        intro = spec.get('intro')
        current = folders.get(mid)
        if current is None:
            print('RENAME_FAILED: no such folder', mid)
            rows.append({'mid': mid, 'title': title, 'intro': intro, 'changed': False, 'ok': False})
            continue
        current_title = current.get('title')
        same = title is None or title == current_title
        if same and intro is not None:
            info = bilibili_read_folder_info(driver, mid)
            same = intro == (info.get('intro') or '')
        if same:
            print('RENAME_SKIPPED:', mid, current_title, 'already current')
            rows.append({'mid': mid, 'title': title, 'intro': intro, 'changed': False, 'ok': True})
            continue
        ok = bilibili_rename_folder(driver, mid, title=title, intro=intro)
        rows.append({'mid': mid, 'title': title, 'intro': intro, 'changed': ok, 'ok': ok})
    return rows


def _bilibili_read_entry(item):
    if isinstance(item, (tuple, list)):
        return '%d:%d' % (int(item[0]), int(item[1]))
    if isinstance(item, str):
        return item
    return '%d:2' % int(item)


def _bilibili_read_avid(item):
    if isinstance(item, (tuple, list)):
        return int(item[0])
    return int(str(item).split(':')[0])


def _bilibili_present(driver, media_id, use_list):
    # resource/ids never lists PGC type-24, and survives resource/list 412s.
    if use_list:
        return {m['id'] for m in bilibili_read_folder_medias(driver, media_id)}
    try:
        return {e['id'] for e in bilibili_read_folder_ids(driver, media_id)}
    except RuntimeError:
        return {m['id'] for m in bilibili_read_folder_medias(driver, media_id)}


def _bilibili_wait_in_folder(driver, media_id, avids, tries=6, sleep=1.5):
    # After a move, list briefly serves the old folder; poll until every avid is listed.
    want = [_bilibili_read_avid(a) for a in avids]
    use_list = any(_bilibili_read_entry(a).endswith(':24') for a in avids)
    for attempt in range(1, tries + 1):
        present = _bilibili_present(driver, media_id, use_list)
        missing = [a for a in want if a not in present]
        if not missing:
            return [], attempt
        if attempt < tries:
            time.sleep(sleep)
    return missing, tries


def bilibili_move_videos(driver, plan, out_path=None, verify=True):
    """[{'target','mid','count','ok','code','missing','resp'}], one row per batch, printed as it goes.

    ok comes from re-pulling the target folder, not from the reply.
    """
    # plan is a dict or a path to it: {"src_media_id": 0, "targets": [{"mid": 0, "name": "folder",
    # "avids": [123, "456:24", (789, 24)]}]}. API: POST /x/v3/fav/resource/move (src_media_id, tar_media_id,
    # mid, resources="<avid>:<type>,...", csrf). The type must be the list entry's own (PGC film / 番剧 are
    # 24); a wrong one is accepted with exactly the {"code": 0, "data": 0} a real move returns, so the reply
    # proves nothing either way. `data` is not a count either (a batch that moved every item still answers
    # 0, and so does one that moved none). Hence verify: ok comes from re-pulling the target folder.
    if isinstance(plan, str):
        plan = json.load(open(plan))
    account, src = bilibili_get_uid(driver), plan['src_media_id']
    results = []
    for t in plan['targets']:
        resources = ','.join(_bilibili_read_entry(a) for a in t['avids'])
        j = bilibili_post_api(driver, '/x/v3/fav/resource/move', {
            'src_media_id': src,
            'tar_media_id': t['mid'],
            'mid': account,
            'resources': resources,
            'platform': 'web'
        })
        code_ok = j.get('code') == 0
        missing, tries = [], 0
        if code_ok and verify:
            missing, tries = _bilibili_wait_in_folder(driver, t['mid'], t['avids'])
        ok = code_ok and not missing
        results.append({
            'target': t['name'],
            'mid': t['mid'],
            'count': len(t['avids']),
            'ok': ok,
            'code': j.get('code'),
            'missing': missing,
            'resp': j
        })
        if ok:
            print('OK  ', t['name'], len(t['avids']), 'items landed',
                  '(settled after %d pull%s)' % (tries, '' if tries == 1 else 's'))
        else:
            print('FAIL', t['name'], len(t['avids']), 'items |', 'code:', j.get('code'), j.get('message'),
                  '| not in target:', missing or '(code rejected)')
        time.sleep(2)
    ok_n = sum(1 for r in results if r['ok'])
    print('DONE %d/%d batches ok' % (ok_n, len(results)))
    if out_path:
        save_json(results, out_path)
    return results


def bilibili_move_plans(driver, plans, out_path=None, verify=True):
    """Combined rows from several move plans (a list of dicts or a path to a JSON list).

    Use when entries come from more than one source folder; each batch still verifies its target.
    """
    if isinstance(plans, str):
        plans = json.load(open(plans))
    results = []
    for plan in plans:
        results.extend(bilibili_move_videos(driver, plan, verify=verify))
    ok_n = sum(1 for r in results if r['ok'])
    print('ALL %d/%d batches ok' % (ok_n, len(results)))
    if out_path:
        save_json(results, out_path)
    return results


def _bilibili_merge_specs(merges):
    if isinstance(merges, str):
        merges = json.load(open(merges))
    if isinstance(merges, dict):
        merges = merges.get('merges', [merges])
    return merges


def bilibili_merge_folders(driver, merges, dry_run=True, verify=True):
    """Merge source folders into target folders and return one result row per merge.

    dry_run defaults True and prints the plan without touching the account. The target is renamed only after
    the move verifies, and src is deleted only after both succeed.
    """
    # merges is a dict, a list of dicts, or a JSON path (a {'merges': [...]} wrapper is unwrapped). Each
    # row takes 'src' and 'tar' media ids, optional 'title'/'intro' renamed onto the target after the move,
    # and optional 'avids' (else every entry of src is read from /x/v3/fav/resource/ids, which keeps PGC
    # type-24 entries resource/list hides). A failed move or a non-empty src leaves it undeleted. Deletion
    # cannot be undone.
    rows = []
    for spec in _bilibili_merge_specs(merges):
        src = spec.get('src', spec.get('src_media_id'))
        tar = spec.get('tar', spec.get('tar_media_id'))
        if src is None or tar is None:
            raise ValueError('bilibili_merge_folders: each merge needs src and tar media ids')
        title = spec.get('title')
        intro = spec.get('intro')
        avids = spec.get('avids', spec.get('src_avids'))
        if avids is None:
            avids = [(e['id'], e.get('type', 2)) for e in bilibili_read_folder_ids(driver, src)]
        avids = list(avids)
        name = title or spec.get('name') or str(tar)
        if dry_run:
            print('DRY  ', src, '->', tar, '|', len(avids), 'items | title:', title or '(keep)',
                  '| delete src after empty')
            rows.append({
                'src': src,
                'tar': tar,
                'count': len(avids),
                'ok': True,
                'dry_run': True,
                'left': None,
                'renamed': None,
                'deleted': None
            })
            continue
        moved = True
        if avids:
            res = bilibili_move_videos(driver, {
                'src_media_id': src,
                'targets': [{
                    'mid': tar,
                    'name': name,
                    'avids': avids
                }]
            },
                                       verify=verify)
            moved = bool(res and res[0]['ok'])
        left = [e['id'] for e in bilibili_read_folder_ids(driver, src)]
        renamed = True
        if moved and not left and (title or intro is not None):
            renamed = bilibili_rename_folder(driver, tar, title=title, intro=intro)
        deleted = False
        if moved and not left and renamed:
            deleted = bilibili_delete_folders(driver, src).get('code') == 0
        ok = moved and not left and renamed and deleted
        rows.append({
            'src': src,
            'tar': tar,
            'count': len(avids),
            'ok': ok,
            'dry_run': False,
            'left': left,
            'renamed': renamed,
            'deleted': deleted
        })
        print(('MERGED' if ok else 'FAIL  '), src, '->', tar, '| items', len(avids), '| left', len(left), '| renamed',
              renamed, '| deleted', deleted)
    return rows


def bilibili_remove_from_folder(driver, avids, media_id, sleep_s=1.5):
    """[{'avid','ok','resp'}] with OK/FAIL printed per entry; avids are ints (type 2) or "<id>:<type>".

    PGC entries are 24. ok comes from code alone; the real proof is a re-pull of the list.
    """
    # API: POST /x/v3/fav/resource/deal (rid, type, del_media_ids, csrf). success_num counts additions
    # only; a delete that worked answers data {"success_num": 0}. A dead entry lingers in the list for a
    # moment after the call. Follow with bilibili_wait_removed, and bilibili_wait_folder_empty before
    # deleting the folder.
    out = []
    for item in avids:
        if isinstance(item, (tuple, list)):
            avid, rtype = int(item[0]), str(item[1])
        elif isinstance(item, str):
            avid, rtype = item.split(':')[:2]
            avid = int(avid)
        else:
            avid, rtype = int(item), '2'
        j = bilibili_post_api(driver, '/x/v3/fav/resource/deal', {
            'rid': avid,
            'type': rtype,
            'add_media_ids': '',
            'del_media_ids': media_id,
            'platform': 'web'
        })
        ok = j.get('code') == 0
        out.append({'avid': avid, 'ok': ok, 'resp': j})
        print(('OK  ' if ok else 'FAIL'), 'del', avid, 'type', rtype, 'from', media_id, '|',
              j.get('message', j.get('raw')))
        time.sleep(sleep_s)
    return out


def bilibili_wait_removed(driver, media_id, avids, timeout=20):
    """The avids still listed in the folder after waiting for removal; [] once all are gone.

    Accepts ints, "<id>:<type>" or [id, type] entries; polls instead of trusting the reply or sleeping.
    """
    # Prints REMOVED or STILL THERE with the remaining avids.
    want = {_bilibili_read_avid(a) for a in avids}

    def read():
        ids = {e['id'] for e in bilibili_read_folder_ids(driver, media_id)}
        return {'still': sorted(want & ids), 'count': len(ids)}

    state, settled = wait_value(read, accept=lambda s: not s['still'], timeout=timeout, tick=1.0)
    still = (state or {}).get('still', sorted(want))
    if settled:
        print('REMOVED', len(want), 'from', media_id, '| entries', (state or {}).get('count', 0))
    else:
        print('STILL THERE', still, 'in', media_id)
    return [] if settled else still


def bilibili_wait_folder_empty(driver, media_id, timeout=20):
    """True once the folder lists no entries and list-all reports media_count 0; False on timeout.

    A folder must be empty before bilibili_delete_folders; polls the ids route and list-all separately.
    """

    def read():
        ids = bilibili_read_folder_ids(driver, media_id)
        row = next((f for f in bilibili_read_folder_list(driver) if f['id'] == media_id), None)
        return {'ids': len(ids), 'count': (row or {}).get('media_count')}

    state, settled = wait_value(read, accept=lambda s: s['ids'] == 0 and s['count'] == 0, timeout=timeout, tick=1.0)
    if settled:
        print('FOLDER EMPTY', media_id)
    else:
        s = state or {}
        print('FOLDER NOT EMPTY', media_id, '| ids', s.get('ids'), '| media_count', s.get('count'))
    return settled
