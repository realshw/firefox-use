"""Send a message in a DeepSeek chat; read the reply once it stops writing."""

import json
import os
import tempfile
import time
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

exec(open("snippets/common/output.py").read())
exec(open("snippets/common/wait.py").read())

DEEPSEEK_JS_COUNT = "return document.querySelectorAll('div.ds-assistant-message-main-content').length"
DEEPSEEK_JS_TEXT = """
// The same selector also matches the "thinking" panel, the typing cursor and the message toolbar; those
// mount before the answer does, each with text of its own. Drop them by class, then take the last one left.
const nodes = [...document.querySelectorAll('div.ds-assistant-message-main-content')];
const denylist = ['thinking', 'typing', 'cursor', 'toolbar', 'timestamp'];
const ok = nodes.filter(n =>
  !denylist.some(d => (n.className || '').toLowerCase().includes(d)) &&
  n.innerText && n.innerText.trim().length > 0
);
if (ok.length === 0) return '';
return ok[ok.length - 1].innerText;
"""

DEEPSEEK_JS_DONE = """
const c = document.querySelector('div.ds-button--circle');
if (!c) return false;
const disabled = (c.className || '').toString().includes('ds-button--disabled');
return disabled && !c.querySelector('.ds-loading');
"""

DEEPSEEK_REPLY_PATH = os.path.join(tempfile.gettempdir(), 'deepseek_reply.txt')


def deepseek_read_reply(driver, since=0.0):
    """Read the last reply; `since` is the return value of deepseek_send_message() when one was just sent."""
    # Completion: while generating, the composer's round button is a stop control; done flips it back to
    # disabled, but the submit spinner also reads disabled. Counting clean ticks to outlast that spinner
    # costs extra seconds per read; instead the previous reply's exact text is vetoed briefly after the
    # send stamp, so fewer ticks suffice. The done flag and text growth coincide.
    js_text = DEEPSEEK_JS_TEXT
    if time.time() - since < 5:
        prev = driver.execute_script(js_text)
        if prev:
            js_text = js_text.replace(
                "if (ok.length === 0) return '';", "if (ok.length === 0) return '';\n"
                "if (Date.now() < %d && ok[ok.length - 1].innerText === %s) return '';" % (int(
                    (since + 5) * 1000), json.dumps(prev)))
            print("VETO: previous reply ignored for %ds after send" % max(0, round(since + 5 - time.time())))
    print("NUM_RESPONSES:", driver.execute_script(DEEPSEEK_JS_COUNT))

    if not driver.execute_script(DEEPSEEK_JS_DONE):
        print("GENERATING - waiting for the stop control to clear")

    # Early exit: do not pay the stability wait on an empty chat; a real reply shows a container, some text
    # or a control still working (the thinking phase included) within seconds.
    grace = 15
    pending = wait_js(driver,
                      "%s || %s || !%s" % (as_expr(DEEPSEEK_JS_COUNT), as_expr(js_text), as_expr(DEEPSEEK_JS_DONE)),
                      grace,
                      tick=1.5)

    if pending:
        t0 = time.time()
        text, settled = wait_value(lambda: driver.execute_script(js_text),
                                   accept=lambda value: driver.execute_script(DEEPSEEK_JS_DONE),
                                   timeout=240,
                                   tick=0.3,
                                   stable_ticks=2,
                                   label="REPLY")
        if settled:
            print("REPLY STABLE after %.1fs" % (time.time() - t0))
        else:
            print("REPLY TIMEOUT after %.1fs - returning last seen" % 240)
            text = text or ""
    else:
        print("REPLY nothing to read (no reply appeared in %ds) - skipping stability wait" % grace)
        text = ""
    if text:
        save_text(text, DEEPSEEK_REPLY_PATH)
    else:
        print("NOTHING SAVED: no reply text")


def deepseek_send_message(driver):
    """Click the composer's send button (the last enabled one); no wait, no confirmation.

    Returns time.time() of the send, the `since` deepseek_read_reply wants during the submit spinner. Falls
    back to Enter when no button is enabled.
    """
    btns = []
    for b in driver.find_elements("css selector", "div.ds-button--circle, button"):
        try:
            cls = b.get_attribute("class") or ""
            if b.is_displayed() and "disabled" not in cls:
                btns.append(b)
        except Exception:  # a button goes stale when the composer re-renders; skip it, do not abort the scan
            pass
    if btns:
        btns[-1].click()
        print("SENT_BUTTON")
    else:
        ActionChains(driver).send_keys(Keys.ENTER).perform()
        print("SENT_ENTER")
    return time.time()
