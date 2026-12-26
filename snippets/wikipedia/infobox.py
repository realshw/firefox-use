"""Print a Wikipedia article's infobox and read one labelled row of it."""

import re

exec(open("snippets/common/wait.py").read())


def wikipedia_read_infobox(driver):
    """Print table.infobox, or NO INFOBOX when the page has none."""
    try:
        print(driver.find_element("css selector", "table.infobox").text)
    except Exception as e:
        print("NO INFOBOX: %s" % type(e).__name__)


def wikipedia_read_infobox_row(driver, label, flags=re.I, timeout=15):
    """Print and return matching infobox row(s) as {"label", "value", "rows"}; missing returns empty.

    `label` matches the th's text as a regex; every matching row is returned in "rows".
    """
    # The row-wise read for "who is the CEO of X": table.infobox holds one <tr> per field, th.infobox-label
    # the name and td.infobox-data the value, which stacks office-holders on separate lines with their role
    # written inline. "Key people" keeps the whole list, not the first name found. The label is matched
    # against the th's text, never the whole infobox; "CEO" appears in many values ("former CEO of Cooley").
    ok = wait_js(driver, "!!document.querySelector('table.infobox')", timeout, 0.5)
    if not ok:
        print("NO INFOBOX: %s" % driver.current_url)
        return {"label": label, "value": "", "rows": []}
    found = driver.execute_script("""
        const re = new RegExp(arguments[0], arguments[1]);
        const out = [];
        document.querySelectorAll('table.infobox tr').forEach(tr => {
          const th = tr.querySelector('th.infobox-label, th');
          const td = tr.querySelector('td.infobox-data, td');
          const clean = s => (s || '').replace(/\\s+/g, ' ').trim();
          if (!th || !td) return;
          const name = clean(th.textContent);
          if (!re.test(name)) return;
          out.push({label: name, value: td.innerText.replace(/\\n{2,}/g, '\\n').trim()});
        });
        return out;
    """, label, "" if not (flags & re.I) else "i")  # re.I is the only flag that survives into JS
    if not found:
        # An article whose infobox has no such field says nothing about who holds the post; read the lead
        # and body next.
        print("NO INFOBOX ROW: %r (%s)" % (label, driver.current_url))
        return {"label": label, "value": "", "rows": []}
    for r in found:
        print("%s: %s" % (r["label"], r["value"]))
    return {"label": found[0]["label"], "value": found[0]["value"], "rows": found}
