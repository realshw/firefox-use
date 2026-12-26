"""Read and send Google Voice SMS threads, one numbered account tab at a time."""

import re
import time
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

exec(open("snippets/common/navigate.py").read())

GOOGLEVOICE_BASE = "https://voice.google.com"
GOOGLEVOICE_MESSAGES_URL = GOOGLEVOICE_BASE + "/u/%d/messages"
GOOGLEVOICE_THREAD_ITEM = "gv-thread-list-item"
GOOGLEVOICE_MESSAGE_ITEM = "gv-message-item"
GOOGLEVOICE_RECIPIENT_INPUT = "input[placeholder='Type a name or phone number']"
GOOGLEVOICE_MESSAGE_INPUT = "textarea.message-input"
GOOGLEVOICE_COMPOSE_BUTTON = '[role="button"][aria-label="Send new message"]'
GOOGLEVOICE_SEND_BUTTON = 'button[aria-label="Send message"]'
GOOGLEVOICE_SEND_TO_OPTION = ".cdk-overlay-pane button.send-to-button"


def googlevoice_account_tab(driver, account):
    """Switch to the Voice tab for /u/<account> and return its handle."""
    # Each signed-in Voice account lives in its own tab; the account index is the only thing that tells two
    # Messages tabs apart, so never match on title.
    handle = tab_with(driver, "/u/%d/" % account)
    if not handle:
        raise RuntimeError("no Google Voice tab for account /u/%d" % account)
    return handle


def googlevoice_read_thread(driver, account, name=None):
    """Return [(direction, text)] for the open thread, oldest first.

    Opens the thread named `name` from the message list when given.
    """
    # direction is 'incoming' or 'outgoing' as set by Voice's own bubble classes, which live on the inner
    # .full-container, not on gv-message-item itself.
    googlevoice_account_tab(driver, account)
    if name is not None:
        _googlevoice_open_thread(driver, name)
    WebDriverWait(driver, 20).until(lambda d: d.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_MESSAGE_ITEM))
    out = []
    for item in driver.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_MESSAGE_ITEM):
        inner = item.find_element(By.CSS_SELECTOR, ".full-container")
        direction = "outgoing" if "outgoing" in (inner.get_attribute("class") or "") else "incoming"
        text = driver.execute_script("return (arguments[0].querySelector('.content') || arguments[0]).innerText;", item)
        out.append((direction, text.strip()))
    return out


def googlevoice_send_message(driver, account, text, name=None, number=None, dry_run=False):
    """Send `text` and return the thread URL once the bubble shows it.

    Types into the open thread when `name` and `number` are omitted; otherwise opens that conversation
    first. Refuses to guess a recipient: starting a new thread needs `number`.
    """
    # The text is read back out of the box before the send key is pressed; a keyboard that cannot produce
    # the text fails here instead of sending an empty message.
    googlevoice_account_tab(driver, account)
    if name is not None:
        _googlevoice_open_thread(driver, name)
    elif number is not None:
        _googlevoice_compose_to(driver, number)
    WebDriverWait(driver, 20).until(lambda d: d.find_element(By.CSS_SELECTOR, GOOGLEVOICE_MESSAGE_INPUT))
    if dry_run:
        return "dry-run: would send %r" % text
    box = driver.find_element(By.CSS_SELECTOR, GOOGLEVOICE_MESSAGE_INPUT)
    _googlevoice_fill_message_box(driver, box, text)
    driver.find_element(By.CSS_SELECTOR, GOOGLEVOICE_SEND_BUTTON).click()
    WebDriverWait(driver, 30).until(lambda d: text in d.execute_script("var e=document.querySelectorAll('%s');"
                                                                       "return e.length ? e[e.length-1].innerText : '';"
                                                                       % GOOGLEVOICE_MESSAGE_ITEM))
    time.sleep(1.5)
    return driver.current_url


def _googlevoice_fill_message_box(driver, box, text):
    # element.send_keys types into the session's focus, and a click on the box lands on the recipient chip
    # above it; the text goes nowhere without a word of complaint. Focus through JS and let the action
    # chain type into that focus. Writing .value straight through JS is no fallback; Angular puts it back.
    value = ""
    for attempt in range(2):
        driver.execute_script("arguments[0].focus();", box)
        if attempt:
            ActionChains(driver).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).send_keys(
                Keys.DELETE).perform()
        ActionChains(driver).send_keys(text).perform()
        time.sleep(0.3)
        value = driver.find_element(By.CSS_SELECTOR, GOOGLEVOICE_MESSAGE_INPUT).get_attribute("value") or ""
        if text in value:
            return
    raise RuntimeError("message box holds %r instead of %r" % (value, text))


def _googlevoice_open_thread(driver, name):
    item = WebDriverWait(driver, 20).until(lambda d: next(
        (e for e in d.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_THREAD_ITEM) if name.split()[0] in e.text), None))
    item.click()
    WebDriverWait(driver, 20).until(lambda d: "itemId=t." in d.current_url)


def _googlevoice_compose_to(driver, number):
    # The compose key toggles, and a draft the panel was closed on keeps itemId=draft in the url. Only
    # the recipient box says whether a compose is really open, and a stale one still carries its chips;
    # start over from the message list.
    if "itemId=" in driver.current_url:
        account = int(re.search(r"/u/(\d+)/", driver.current_url).group(1))
        driver.get(GOOGLEVOICE_MESSAGES_URL % account)
    if not driver.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_RECIPIENT_INPUT):
        # The compose key is a mat-ripple DIV with role=button and an aria-label, not a <button> carrying
        # the text.
        WebDriverWait(driver,
                      20).until(lambda d: d.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_COMPOSE_BUTTON))[0].click()
    box = WebDriverWait(driver, 20).until(lambda d: d.find_element(By.CSS_SELECTOR, GOOGLEVOICE_RECIPIENT_INPUT))
    box.click()
    # One key at a time: Angular builds the suggestion overlay from keydown events; send_keys(number) in
    # one go fills the box and renders nothing.
    for ch in number:
        box.send_keys(ch)
    # The overlay is the only contact list the compose panel owns; the keypad's gv-contact-item rows sit
    # on the far right and dial when clicked.
    option = WebDriverWait(
        driver, 20).until(lambda d: next(iter(d.find_elements(By.CSS_SELECTOR, GOOGLEVOICE_SEND_TO_OPTION)), None))
    option.click()
    WebDriverWait(
        driver,
        20).until(lambda d: d.execute_script("return /[1-9]\\d* recipients? added/.test(document.body.innerText);"))


# "Call as" sits above the compose box on Messages and names the line this account dials from; the number
# in the header tooltip or the account chip is the Google account, not the Voice line.
_GOOGLEVOICE_CALL_AS_JS = r"""
const t = document.body.innerText;
const m = /Call as\s*\n?\s*(\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4})/.exec(t);
return m ? m[1] : '';
"""


def googlevoice_open_account_messages(driver, account):
    """Leave the Messages page for /u/<account> open in a tab of its own and return that tab's handle."""
    # Two signed-in accounts share voice.google.com; that is the trap. site_tab() sees the same host and
    # navigates the tab already open, so a session that visits both accounts ends up with one tab carrying
    # /u/1 and tab_with() finding no tab for /u/0. The account index in the path is the only thing that
    # tells the tabs apart; a missing account gets a tab opened here rather than through goto().
    handle = tab_with(driver, "/u/%d/messages" % account)
    if handle:
        return handle
    driver.switch_to.new_window("tab")
    driver.get(GOOGLEVOICE_MESSAGES_URL % account)
    if not wait_js(driver, "!!document.body && document.body.innerText.includes('Send new message')", 30):
        raise RuntimeError("/u/%d Messages page never rendered" % account)
    return driver.current_window_handle


def googlevoice_own_number(driver, account):
    """Return the Voice number /u/<account> texts from, or raise when the page shows no line."""
    # The line is named lazily as the app hydrates; the read is a wait rather than the first empty pass. An
    # account with no Voice number never shows "Call as" and raises here instead of texting to a guess.
    googlevoice_account_tab(driver, account)
    number, ok = wait_value(lambda: driver.execute_script(_GOOGLEVOICE_CALL_AS_JS), timeout=30)
    if not ok:
        raise RuntimeError("/u/%d shows no 'Call as' number" % account)
    return number


def _googlevoice_open_thread_with(driver, snippet):
    row, ok = wait_value(lambda: next(
        (e for e in driver.find_elements("css selector", GOOGLEVOICE_THREAD_ITEM) if snippet in e.text), None),
                         timeout=30)
    if not ok:
        raise RuntimeError("no thread row carrying %r" % snippet)
    row.click()
    if not wait_js(driver, "location.href.indexOf('itemId=t.') > 0", 20):
        raise RuntimeError("the thread with %r never opened" % snippet)


def googlevoice_text_other_account(driver, from_account, to_account, text, timeout=120):
    """Text `text` from one account's Voice line to another's and return {'to', 'sent_url', 'received'}.

    Proof is the receiving bubble; delivery on Voice is a few seconds behind the send.
    """
    # The recipient is read off the second account's own page, so the message cannot go to a leftover
    # draft's chip. Proof is the receiving bubble, not the sender's: the second account's thread list is
    # watched for text, that row is opened, and the last incoming bubble has to carry it within timeout
    # seconds. A single immediate read would call it lost.
    to_number = googlevoice_own_number(driver, to_account)
    sent_url = googlevoice_send_message(driver, from_account, text, number=to_number)
    googlevoice_account_tab(driver, to_account)
    deadline = time.time() + timeout
    got = None
    while time.time() < deadline:
        rows = driver.find_elements("css selector", GOOGLEVOICE_THREAD_ITEM)
        if any(text in e.text for e in rows):
            _googlevoice_open_thread_with(driver, text)
            bubbles = googlevoice_read_thread(driver, to_account)
            if bubbles and bubbles[-1][0] == "incoming" and text in bubbles[-1][1]:
                got = bubbles[-1][1]
                break
        time.sleep(2)
    print("TEXTED: /u/%d -> %s | received on /u/%d: %s" % (from_account, to_number, to_account, "yes" if got else "NO"))
    return {"to": to_number, "sent_url": sent_url, "received": got}
