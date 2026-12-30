"""Type into a page's composer and prove the text landed by reading it back."""

import random
import shutil
import subprocess
import time
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

exec(open("snippets/common/wait.py").read())

_JS_CARET_END = r"""
// Put the caret at the end of what is already there; retyping then appends the missing tail instead of
// landing in the middle. Textareas take setSelectionRange; a contenteditable needs a collapsed Range.
const el = arguments[0];
el.focus();
if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
  el.setSelectionRange(el.value.length, el.value.length);
  return true;
}
const r = document.createRange();
r.selectNodeContents(el);
r.collapse(false);
const s = window.getSelection();
s.removeAllRanges();
s.addRange(r);
return true;
"""

_JS_CLEAR = r"""
// Empty the composer: a textarea empties through .value; a contenteditable only through a selection
// covering its contents plus execCommand('delete'). The returned length is the read-back proof.
const el = arguments[0];
el.focus();
if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
  el.value = '';
  return 0;
}
const r = document.createRange();
r.selectNodeContents(el);
const s = window.getSelection();
s.removeAllRanges();
s.addRange(r);
document.execCommand('delete');
return (el.innerText || '').length;
"""


def composer(driver, selector=None, timeout=20):
    """The visible field to type into: contenteditable, or whatever selector the site needs.

    Waits for the field to mount; raises RuntimeError when none is visible.
    """
    sel = selector or "[contenteditable='true']"
    # The field mounts a beat after readyState; wait for it rather than failing a load in progress.
    el, _ = wait_value(lambda: next((e for e in driver.find_elements("css selector", sel) if e.is_displayed()), None),
                       timeout=timeout,
                       tick=0.3)
    if el is None:
        raise RuntimeError("no visible composer matching %s" % sel)
    return el


def _norm(s):
    return s.replace("\u00a0", " ").replace("\u200b", "").strip()


def _read(el):
    # contenteditable has no .value; a textarea's .text is empty.
    if el.tag_name in ("textarea", "input"):
        return _norm(el.get_attribute("value") or "")
    return _norm(el.text)


def _focus(driver, el):
    for _ in range(2):
        el.click()
        time.sleep(0.3)
        if driver.execute_script("return document.activeElement === arguments[0]", el):
            return True
    print("FOCUS: composer never took focus")
    return False


def _paste(driver, text):
    if not shutil.which("xclip"):
        print("PASTE: no xclip - typing instead")
        return False
    try:
        subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print("PASTE: xclip failed (%s) - typing instead" % type(e).__name__)
        return False
    ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
    print("PASTED: %d chars" % len(text))
    return True


def _VERIFIED_SETTLE(el, target, timeout=2.0, tick=0.1):
    typed, _ = wait_value(lambda: _read(el), accept=lambda v: v == target, timeout=timeout, tick=tick)
    return typed or ""


def type_verified(driver, msg, selector=None, chunk=24, delay=(0.06, 0.14), tries=3, paste_over=80):
    """Type msg (paste first when long) and verify the read-back; True only when it matches exactly.

    Long text is pasted first with chunked keys as fallback; a short chunk is retyped from the missing tail.
    """
    el = composer(driver, selector)
    target = _norm(msg)
    # Paste is async: confirm activeElement, then poll the read-back. Chunked keys are the fallback.
    if len(target) >= paste_over and _focus(driver, el) and _paste(driver, target):
        typed = _VERIFIED_SETTLE(el, target)
        print("SETTLE: read back %d/%d chars" % (len(typed), len(target)))
    for attempt in range(tries):
        typed = _read(el)
        if typed == target:
            break
        if typed and not target.startswith(typed):
            if attempt == 0:
                print("DRIFT: editor rewrote the paste (%r); clearing it" % typed[:40])
                print("CLEARED:", driver.execute_script(_JS_CLEAR, el))
                continue
            raise RuntimeError("composer drifted off the message: %r" % typed[:60])
        # Verification reads the page, not send_keys; the read-back is the proof. A composer that drops
        # fast keystrokes needs chunk=1 and a steady delay to type one character at a time.
        driver.execute_script(_JS_CARET_END, el)
        rest = target[len(typed):]
        for i in range(0, len(rest), chunk):
            el.send_keys(rest[i:i + chunk])
            time.sleep(random.uniform(*delay))
    typed = _read(el)
    ok = typed == target
    print("VERIFIED_TYPED: %s | chars: %d/%d" % (ok, len(typed), len(target)))
    return ok
