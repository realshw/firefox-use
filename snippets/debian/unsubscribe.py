"""Unsubscribe an address from a lists.debian.org mailing list through the list's web form."""

exec(open("snippets/common/navigate.py").read())

DEBIAN_LIST_URL = "https://lists.debian.org/%s/"

# The list page's one form: user_email + list + action=Subscribe|Unsubscribe, posted to /cgi-bin/subscribe.pl
DEBIAN_FORM_JS = """
// outerHTML, not a filled-and-submitted form; the caller posts the fields from this tab so the site's
// proof-of-work cookie rides along, and reads what Debian answers.
const form = document.querySelector('form[action*="subscribe.pl"]');
return form ? form.outerHTML : '';
"""


def debian_unsubscribe(driver, list_name, address, dry_run=True):
    """Submit the unsubscribe form for `list_name`, and return the page Debian answers with.

    dry_run fills the address in and leaves the button alone, returning ''.
    """
    # Debian takes the request as a *request* only: it mails a "CONFIRM <token>" message to `address`, and
    # the subscription stands until that message is answered with the token in the subject; see
    # https://www.debian.org/MailingLists/#subunsub. The site sits behind a proof-of-work cookie; the form
    # must be posted from this browser, not with a bare request.
    goto(driver, DEBIAN_LIST_URL % list_name)
    wait_js(driver, "document.querySelector('input[name=user_email]') !== null")
    # The form is not ready when its fields are; the site's proof-of-work script fills it in afterwards.
    # Read it once it has stopped changing rather than a second after it appeared.
    form, _ = wait_value(lambda: driver.execute_script(DEBIAN_FORM_JS), timeout=10, tick=0.5, stable_ticks=2)
    print("DEBIAN: form = %s" % (form or "")[:160].replace("\n", " "))
    field = driver.find_element("css selector", "input[name=user_email]")
    field.clear()
    field.send_keys(address)
    if dry_run:
        print("DEBIAN: dry_run - would unsubscribe %s from %s" % (address, list_name))
        return ""
    button = driver.execute_script("""
    return [...document.querySelectorAll('input[type=submit]')].find(b => b.value === 'Unsubscribe');
    """)
    driver.execute_script("arguments[0].click()", button)
    wait_js(driver,
            "document.body.innerText.length>0 && !document.querySelector('form[action*=\"subscribe.pl\"]')",
            timeout=30)
    # The answer is the whole body; take it once it has stopped changing, which is the form's own deadline.
    answer, _ = wait_value(lambda: driver.execute_script("return document.body.innerText.trim()"),
                           timeout=10,
                           tick=0.5,
                           stable_ticks=2)
    print("DEBIAN: %s | %s" % (driver.current_url, answer.splitlines()[0] if answer else ""))
    return answer
