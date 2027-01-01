#!/usr/bin/env python3
"""Extract selenium blocks from pi sessions.

usage: scripts/extract.py --out DIR [UUID|DATE|START..END ...]

Mechanical extraction only; targets are exact session UUIDs, local dates, or inclusive START..END ranges.
Omit targets to extract every session.
"""

import argparse
import collections
import datetime
import glob
import json
import os
import re
from pathlib import Path

SESSIONS = Path(os.environ.get("PI_CODING_AGENT_DIR", "~/.pi/agent")).expanduser() / "sessions"

ERROR_RE = re.compile(
    r"Traceback \(most recent call last\):|Error:|^ERR |not at the .* prompt|timed out|NoSuch[A-Za-z]*Exception:", re.M)
RAW_RE = re.compile(
    r"find_element|By\.|execute_script|Keys\.|ActionChains|driver\.title|driver\.current_url|"
    r"gitlab_api_get|github_api_get|page_text\(driver\).*find|t\.find\(",
    re.S,
)
SNIPPET_RE = re.compile(r'exec\(open\("(snippets/[^"]+)"\)\.read\(\)\)')
EXEC_RE = re.compile(
    r"""(?:^|[;&|]|(?<![\w])[(])\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+|(?:time|env|sudo)(?:\s+-\S+)*\s+|"""
    r"""timeout\s+(?:-\S+\s+)*\S+\s+|python(?:3(?:\.\d+)?)?\s+(?:-\S+\s+)*)*"""
    r"""(?:['"](?:\./)?(?:[\w./${}~-]*/)?scripts/exec\.py['"]|"""
    r"""(?:\./)?(?:[\w./${}~-]*/)?scripts/exec\.py)(?=\s|[;&|]|$)""")
HEREDOC_RE = re.compile(r"""<<-?\s*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1(?=\s*(?:[|;&)>]|$))""")
UUID_RE = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
TEMP_REPL_RE = re.compile(r'tmux\s+new-session\b[^\n]*\bpython3\s+-i\b')
DATE_RE = re.compile(r'\d{4}-\d{2}-\d{2}')


def parse_ts(value):
    try:
        return datetime.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (AttributeError, ValueError):
        return None


def parse_target(value):
    """Return a lowercase UUID string or an inclusive (start, end) date tuple."""
    value = value.strip()
    if UUID_RE.fullmatch(value):
        return value.lower()
    start, sep, end = value.partition('..')
    end = end if sep else start
    if not (DATE_RE.fullmatch(start) and DATE_RE.fullmatch(end)):
        raise ValueError('expected UUID, YYYY-MM-DD, or START..END: %r' % value)
    try:
        start, end = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    except ValueError as exc:
        raise ValueError('bad target %r: %s' % (value, exc)) from exc
    if end < start:
        raise ValueError('empty date range: %r' % value)
    return start, end


def _inline_stdin(line, match):
    """True when the matched invocation receives its block inline or via stdin."""
    if match.group(0).lstrip().startswith('|'):
        return True
    return '<' in re.split(r'[;&|]', line[match.end():], maxsplit=1)[0]


def block_label(command):
    """A label for the scripts/exec.py block, or '' when the command is not a block."""
    # Temporary python3 -i tmux harnesses test scripts/exec.py itself and are not browser blocks.
    if TEMP_REPL_RE.search(command):
        return ''
    lines = command.strip().splitlines()
    heredoc_end = None
    for index, line in enumerate(lines):
        if heredoc_end is not None:
            if line == heredoc_end:
                heredoc_end = None
            continue
        match = EXEC_RE.search(line)
        if match:
            following = lines[index + 1].strip() if index + 1 < len(lines) else ''
            if following:
                return following
            if _inline_stdin(line, match):
                return line.strip()
        heredoc = HEREDOC_RE.search(line)
        if heredoc:
            heredoc_end = heredoc.group(2)
    return ''


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(x.get('text', '') for x in content if isinstance(x, dict) and x.get('type') == 'text')
    return ''


def read_session(path):
    events = []
    by_id = {}
    first_ts = None
    match = UUID_RE.search(Path(path).stem)
    session_id = match.group(0) if match else Path(path).stem
    with open(path, errors='replace') as fh:
        for line in fh:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            first_ts = min(filter(None, (first_ts, parse_ts(obj.get('timestamp')))), default=None)
            if obj.get('type') == 'session' and obj.get('id'):
                session_id = obj['id']
            if obj.get('type') != 'message':
                continue
            message = obj.get('message') or {}
            content = message.get('content')
            if message.get('role') == 'assistant' and isinstance(content, list):
                for item in content:
                    if not (isinstance(item, dict) and item.get('type') == 'toolCall' and item.get('name') == 'bash'):
                        continue
                    command = (item.get('arguments') or {}).get('command', '')
                    label = block_label(command)
                    if label:
                        event = {
                            'id': item.get('id'),
                            'ts': obj.get('timestamp', ''),
                            'cmd': command,
                            'label': label,
                            'out': '',
                        }
                        events.append(event)
                        by_id[event['id']] = event
            elif message.get('role') == 'bashExecution':
                command = message.get('command') or ''
                label = block_label(command)
                if label:
                    events.append({
                        'id': None,
                        'ts': obj.get('timestamp', ''),
                        'cmd': command,
                        'label': label,
                        'out': text_of(message.get('output')),
                    })
            elif message.get('role') == 'toolResult':
                event = by_id.get(message.get('toolCallId'))
                if event:
                    event['out'] = text_of(message.get('content'))
    return {
        'session_id': session_id,
        'first_ts': first_ts or os.path.getmtime(path),
        'events': events,
        'path': path,
    }


def write_output(out_dir, sessions):
    out_dir.mkdir(parents=True, exist_ok=True)
    events = []
    with open(out_dir / 'summary.txt', 'w', encoding='utf-8') as summary:
        for session_no, info in enumerate(sessions, 1):
            folder = out_dir / f'session-{session_no:03d}'
            folder.mkdir(exist_ok=True)
            for block_no, event in enumerate(info['events'], 1):
                status = 'ERR' if ERROR_RE.search(event['out']) else 'OUT'
                event['status'] = status
                rel = f'{folder.name}/block-{block_no:04d}.txt'
                with open(out_dir / rel, 'w', encoding='utf-8') as fh:
                    fh.write('session %s\n' % info['session_id'])
                    fh.write('call %s\n' % (event['id'] or ''))
                    fh.write('file %s\n' % info['path'])
                    fh.write('ts %s\n' % event['ts'])
                    fh.write('status %s\n\n' % status)
                    fh.write(event['cmd'] + '\n--- %s ---\n' % status)
                    fh.write(event['out'][:6000] + '\n')
                first_out = event['out'].splitlines()[0][:70] if event['out'] else ''
                summary.write('%s %s %s %s -> %s\n' % (event['ts'][:16], status, rel, event['label'][:90], first_out))
                events.append(event)
    return events


def extract(paths, targets, out_dir):
    uuids = {target for target in targets if isinstance(target, str)}
    ranges = [target for target in targets if not isinstance(target, str)]
    sessions = []
    matched_sessions = 0
    for path in paths:
        if targets and uuids and not ranges and not any(u in os.path.basename(path).lower() for u in uuids):
            continue
        info = read_session(path)
        day = datetime.datetime.fromtimestamp(info['first_ts']).date()
        matched = (not targets or info['session_id'].lower() in uuids
                   or any(start <= day <= end for start, end in ranges))
        if matched:
            matched_sessions += 1
            if info['events']:
                sessions.append(info)
    events = write_output(out_dir, sessions)
    loads = collections.Counter(s for event in events for s in SNIPPET_RE.findall(event['cmd']))
    print('SCRATCH:', out_dir)
    print('MATCHED SESSIONS:', matched_sessions)
    print('SESSIONS:', len(sessions))
    print('BLOCKS:', len(events))
    print('ERROR BLOCKS:', sum(event['status'] == 'ERR' for event in events))
    print('RAW BLOCKS:', sum(bool(RAW_RE.search(event['cmd'])) for event in events))
    print('SNIPPET LOADS:', ', '.join('%d %s' % (n, s) for s, n in loads.most_common()) or 'none')


def main():
    # Selects sessions, recognises scripts/exec.py block invocations, pairs calls with results, and writes
    # DIR/session-NNN/block-NNNN.txt plus DIR/summary.txt. Prints matched and extracted session, block, and
    # snippet-load stats; ERR and raw flags are heuristics for review, not verdicts. Review and edit decisions
    # live in SKILL.md.
    parser = argparse.ArgumentParser(description='Extract selenium blocks from pi sessions.')
    parser.add_argument('targets',
                        nargs='*',
                        metavar='TARGET',
                        help='session UUID, YYYY-MM-DD date, or START..END range; omit for all sessions')
    parser.add_argument('--out', required=True, help='directory for summary.txt and block files')
    args = parser.parse_args()
    try:
        targets = [parse_target(target) for target in args.targets]
    except ValueError as exc:
        parser.error(str(exc))
    paths = sorted(glob.glob(str(SESSIONS / '**/*.jsonl'), recursive=True), key=os.path.getmtime)
    extract(paths, targets, Path(args.out))


if __name__ == '__main__':
    main()
