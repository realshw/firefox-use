"""Write text, JSON or bytes output, and pad printed tables to a display width counting CJK as two."""

import json
import os
import tempfile
import unicodedata


def width(text):
    """Display columns taken by text; terminal columns count CJK characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in str(text))


def pad(text, columns, align='<'):
    """text widened to `columns` display columns with trailing or leading spaces; never truncates.

    align '<' pads right; anything else pads left.
    """
    # Without it every Chinese folder title in a printed table drifts one column right per character.
    fill = ' ' * max(0, columns - width(text))
    return (str(text) + fill) if align == '<' else (fill + str(text))


def save_text(text, out_path=None, name="output.txt", note=""):
    """Write text to out_path (or <tempdir>/name); print SAVED line; return the path.

    `note` adds what else belongs on the line (a content type, a page count).
    """
    # One print shape for every snippet that leaves text behind; a later block finds the file again from
    # that line. The size printed is always the file's own.
    path = out_path or os.path.join(tempfile.gettempdir(), name)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("SAVED: %s (%d chars%s)" % (path, len(text), ", " + note if note else ""))
    return path


def save_json(data, out_path=None, name="output.json", note=""):
    """Write data as indented UTF-8 JSON to out_path (or <tempdir>/name); print SAVED and return the path.

    Creates missing parent directories and keeps non-ASCII text readable.
    """
    return save_text(json.dumps(data, ensure_ascii=False, indent=1),
                     out_path or os.path.join(tempfile.gettempdir(), name),
                     note=note)


def save_bytes(data, out_path=None, name="output.bin", note=""):
    """Write bytes-like data to out_path (or <tempdir>/name); print SAVED and return the path.

    Creates missing parent directories and writes the payload unchanged.
    """
    # Use for fetched binaries, never text encoding, so an archive or executable is not corrupted.
    path = out_path or os.path.join(tempfile.gettempdir(), name)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print("SAVED: %s (%d bytes%s)" % (path, len(data), ", " + note if note else ""))
    return path
