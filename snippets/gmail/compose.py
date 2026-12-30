"""Write, attach to, send or discard a Gmail message; reply to an open conversation."""

import os
import time
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.keys import Keys

exec(open("snippets/common/navigate.py").read())

# Drafts the user closed stay in the DOM at zero size; every lookup here is among the visible ones only.
_GMAIL_SEND_JS = """
return [...document.querySelectorAll('div[role=button]')]
  .find(e => /^Send/.test((e.getAttribute('aria-label') || '').trim())
             && e.getBoundingClientRect().width > 0) || null;
"""

_GMAIL_DISCARD_JS = """
const d = [...document.querySelectorAll('div[role=button]')]
  .filter(e => /Discard draft/.test(e.getAttribute('aria-label') || '')
               && e.getBoundingClientRect().width > 0).pop();
if (d) d.click();
"""

_GMAIL_CONFIRM_DISCARD_JS = """
const ok = [...document.querySelectorAll('div[role=dialog] div[role=button]')]
  .find(e => /^(Discard|OK|Yes)/i.test(e.innerText.trim()));
if (ok) ok.click();
"""


def gmail_send_button(driver):
    """The visible Send key, or None while the compose has not finished mounting.

    The caller prints its aria-label instead of assuming the state.
    """
    return driver.execute_script(_GMAIL_SEND_JS)


def gmail_discard(driver):
    """Throw the open compose away, answering Gmail's "Discard draft?" prompt when it appears."""
    # Empty drafts close without the prompt; the confirmation is clicked only when it shows.
    driver.execute_script(_GMAIL_DISCARD_JS)
    time.sleep(1)
    driver.execute_script(_GMAIL_CONFIRM_DISCARD_JS)
    time.sleep(1)


GMAIL_ATTACH_INPUT = "input[type=file]"
GMAIL_ATTACH_CHIPS = "div.dL"
_GMAIL_NAMES_JS = "Array.from(document.querySelectorAll('%s')).map(function(e){return e.innerText.trim()})" % (
    GMAIL_ATTACH_CHIPS)


def gmail_attach(driver, files, timeout=90):
    """Upload `files` into the open compose and return the attachment chips Gmail ends up showing.

    Waits for every name to show; raises RuntimeError if an upload never appears.
    """
    # Gmail parks its file inputs off-screen rather than hiding them, so send_keys reaches them. The last
    # one is the compose on top; earlier ones belong to composes that already closed. That input is rebuilt
    # after every upload; look it up again file by file, since one kept from the first pass goes stale on
    # the second. The send key silently does nothing while an upload runs, and an empty "sent" message is
    # the result. Chips read "name (size)"; the check is a prefix, not equality.
    if not files:
        return []
    for path in files:
        if not os.path.isfile(path):
            raise RuntimeError("gmail_attach: no such file %r" % path)
        name = os.path.basename(path)
        before = _gmail_attach_names(driver)
        for attempt in range(3):
            inputs = driver.find_elements("css selector", GMAIL_ATTACH_INPUT)
            if not inputs:
                raise RuntimeError("gmail_attach: no file input under the compose")
            try:
                inputs[-1].send_keys(path)
                break
            except StaleElementReferenceException:
                if attempt == 2:
                    raise
                time.sleep(0.5)
        if not wait_js(
                driver, "(%s).some(function(n){return n.indexOf(%r)===0})" % (_GMAIL_NAMES_JS, name), timeout=timeout):
            raise RuntimeError("gmail_attach: %r never showed up (chips were %r)" % (name, before))
    return _gmail_attach_names(driver)


def _gmail_attach_names(driver):
    return driver.execute_script("return %s;" % _GMAIL_NAMES_JS)


GMAIL_COMPOSE_BASE = "https://mail.google.com/mail/u/0/"

_GMAIL_COMPOSE_JS = """
const box = document.querySelector('div[aria-label="Message Body"]');
if (!box) return null;
return {body: box.innerText,
        subject: [...document.querySelectorAll('input[name=subjectbox]')].map(e => e.value)};
"""


def gmail_compose(driver, to, subject, body, dry_run=True, files=None, timeout=20):
    """Fill a fresh compose with (to, subject, body); send it, or discard it when dry_run.

    `files` are local paths uploaded before the send key is pressed.
    """
    # Gmail's compose button and fields are addressed by aria-label, which survives the class-name churn.
    # The send button's label changes with the compose it belongs to; it is printed before it is clicked.
    site_tab(driver, GMAIL_COMPOSE_BASE)
    if not driver.execute_script("""
    const b = [...document.querySelectorAll('div[role=button]')]
      .find(e => /Compose/.test(e.innerText || '') && e.getBoundingClientRect().width > 0);
    if (b) b.click();
    return !!b;
    """):
        raise RuntimeError("gmail_compose: no Compose button on the page")
    wait_js(driver, "document.querySelector('input[aria-label=\"To recipients\"]') !== null", timeout=timeout)
    time.sleep(1)
    field = driver.find_element("css selector", "input[aria-label='To recipients']")
    field.click()
    field.send_keys(to)
    # Enter commits the chip; a recipient left as typed text is not a recipient, and Send refuses.
    field.send_keys(Keys.ENTER)
    time.sleep(0.5)
    driver.find_element("css selector", "input[name=subjectbox]").send_keys(subject)
    box = driver.find_element("css selector", "div[aria-label='Message Body']")
    box.click()
    box.send_keys(body)
    time.sleep(0.5)
    chips = gmail_attach(driver, files or [])
    if chips:
        print("GMAIL_COMPOSE: attached %r" % (chips, ))
    state = driver.execute_script(_GMAIL_COMPOSE_JS)
    send = gmail_send_button(driver)
    label = send.get_attribute("aria-label") if send else ''
    print("GMAIL_COMPOSE: to=%r subject=%r send=%r" % (to, subject, label))
    if dry_run:
        gmail_discard(driver)
        print("GMAIL_COMPOSE: dry_run - draft discarded, nothing sent")
        return False
    button = gmail_send_button(driver)
    print("GMAIL_COMPOSE: sending via %r" % button.get_attribute("aria-label"))
    button.click()
    time.sleep(3)
    print("GMAIL_COMPOSE: %s" % (driver.execute_script("const a=document.querySelector('div[role=alert],span.bAq');"
                                                       "return a ? a.innerText.trim() : 'compose closed';")))
    return True


_GMAIL_REPLY_STATE_JS = """
const input = document.querySelector('div[aria-label="Message Body"]');
if (!input) return null;
const to = [...document.querySelectorAll('span[email]')].map(e => e.getAttribute('email'));
const subj = [...document.querySelectorAll('input[name=subjectbox]')].map(e => e.value);
return {to: to, subject: subj, visible: [...document.querySelectorAll('span[email]')].length};
"""


def gmail_reply(driver, body="", dry_run=True, files=None, timeout=20):
    """Compose a reply to the open conversation; send it unless dry_run, which discards the draft.

    `files` are local paths uploaded first via gmail_attach().
    """
    # The reply goes to the From address of the message; open a message whose sender is the address that
    # must receive it. The send button's own label says what the send does besides sending; the call prints
    # it.
    reply = """const el = [...document.querySelectorAll('span.ams.bkH')]
      .find(e => e.innerText.trim() === 'Reply' && e.getBoundingClientRect().width > 0);
    if (el) el.click();
    return !!el;"""
    if not driver.execute_script(reply):
        raise RuntimeError("gmail_reply: no Reply button; is a conversation open?")
    wait_js(driver, "document.querySelectorAll('div[aria-label=\"Message Body\"]').length>0", timeout=timeout)
    time.sleep(1)
    fields = driver.execute_script(_GMAIL_REPLY_STATE_JS)
    print("GMAIL_REPLY: to=%s subject=%r" % (fields["to"][-1:], fields["subject"][:1]))
    box = driver.find_element("css selector", "div[aria-label='Message Body']")
    box.click()
    if body:
        box.send_keys(body)
    chips = gmail_attach(driver, files or [])
    if chips:
        print("GMAIL_REPLY: attached %r" % (chips, ))
    if dry_run:
        gmail_discard(driver)
        print("GMAIL_REPLY: dry_run - draft discarded, nothing sent")
        return False
    button = gmail_send_button(driver)
    print("GMAIL_REPLY: sending via %r" % button.get_attribute("aria-label"))
    button.click()
    time.sleep(3)
    snack = driver.execute_script("const a=document.querySelector('div[role=alert],span.bAq');"
                                  "return a ? a.innerText.trim() : '';")
    print("GMAIL_REPLY: %s" % (snack or "compose closed"))
    return True
