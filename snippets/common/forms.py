"""List visible form controls and buttons on a page."""

_FORMS_JS = r"""
return [...document.querySelectorAll('input, select, textarea, button')]
  .filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  })
  .map(e => ({
    tag: e.tagName.toLowerCase(),
    type: (e.type || '').toLowerCase(),
    name: e.name || '',
    id: e.id || '',
    testid: e.getAttribute('data-testid') || '',
    text: (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 120),
    value: e.value || '',
    checked: (e.type === 'checkbox' || e.type === 'radio') ? !!e.checked : null,
    disabled: !!e.disabled,
    aria: e.getAttribute('aria-label') || ''
  }));
"""


def form_controls_list(driver):
    """Every visible input, select, textarea and button as a dict of its identifying attributes.

    Includes live value, visible text, aria-label, data-testid, and checked (bool for checkbox/radio, else
    None).
    """
    # Hidden inputs are skipped by the JS visibility filter; they cannot be clicked or typed.
    return driver.execute_script(_FORMS_JS) or []
