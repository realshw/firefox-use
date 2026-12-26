"""Every wait in this skill: poll a read until its value is truthy or passes a predicate."""

import time


def wait_value(read, accept=None, timeout=25, tick=0.5, stable_ticks=1, label=None):
    """(value, settled): the last value read, and whether the loop ended on its condition.

    `read` returns the value; it counts once truthy and, given `accept`, passing. stable_ticks=n>1 waits
    for n equal reads. Exceptions in read or accept mean "not yet"; `label` controls whether they print.
    """
    # The one loop under every wait here.
    t0 = time.time()
    last = None
    hits = 0
    while True:
        if time.time() - t0 >= timeout:
            return last, False
        try:
            value = read()
        except Exception as e:  # a read naming a node throws while it is unmounted; that is "not yet"
            if label:
                print("WAIT_ERR:", type(e).__name__, str(e)[:120])
            value = None
        # stable_ticks=1 ends on the first acceptable value; n>1 needs n later equal reads, so a reply still
        # arriving never looks settled.
        ok = bool(value)
        if ok and accept is not None:
            try:
                ok = bool(accept(value))
            except Exception as e:  # same for the completion check: an unmounted node means "not done"
                if label:
                    print("WAIT_ERR(accept):", type(e).__name__, str(e)[:120])
                ok = False
        if ok and stable_ticks <= 1:
            return value, True
        if ok and value == last:
            hits += 1
            if hits >= stable_ticks:
                return value, True
        else:
            hits = 0
        last = value
        time.sleep(tick)


def _run(driver, js, block):
    return driver.execute_script(js) if block else driver.execute_script("return (%s);" % js)


def wait_js(driver, expr, timeout=25, tick=0.5):
    """True as soon as the JS expression evaluates truthy, False once timeout seconds pass.

    Always returns a bool, never the expression's value. Wrap a JS block that ends in `return` with
    as_expr() before passing it.
    """
    # The expression form of wait_value. Read a value with wait_value(lambda: driver.execute_script(...))
    # or page_text() instead. Sent raw, a block ending in `return` only times out, because wait_value treats
    # a throwing read as "not yet". Pass a timeout when the site is slower than the default.
    _, settled = wait_value(lambda: _run(driver, expr, False), timeout=timeout, tick=tick)
    return settled


def as_expr(js):
    """Wrap a JS block that ends in `return` so wait_js can take it as an expression."""
    return "(function(){%s})()" % js
