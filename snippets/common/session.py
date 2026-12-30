"""Attach to the running Firefox, and reconnect after a dead session or a lost window."""

import __main__
import os
import shutil
import time
from contextlib import contextmanager

from selenium.common.exceptions import NoSuchWindowException
from selenium.webdriver import Firefox
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.remote.webdriver import WebDriver


@contextmanager
def script_timeout(driver, timeout):
    """Context manager setting Firefox's async-script ceiling and matching Selenium HTTP read timeout.

    Restores the HTTP timeout on exit; leaves the browser script timeout at `timeout`.
    """
    driver.set_script_timeout(timeout)
    # FirefoxRemoteConnection defaults the HTTP read timeout to 120s, so execute_async_script with a longer
    # timeout still fails with urllib3 ReadTimeout once the browser takes over 120s to answer, such as
    # fetching a multi-GB blob before download_blob_url saves it.
    config = getattr(getattr(driver, "command_executor", None), "client_config", None)
    previous = getattr(config, "timeout", None)
    if config is not None and (previous is None or previous < timeout):
        config.timeout = timeout
    try:
        yield
    finally:
        if config is not None and config.timeout != previous:
            config.timeout = previous


def _alive(driver):
    try:
        if not driver.window_handles:
            return False
    except Exception:
        return False  # geckodriver or the session itself no longer answers
    try:
        driver.current_url
    except NoSuchWindowException:
        return False
    except Exception:
        return True  # a privileged tab may refuse the url read, but the session answers
    return True


def _kill_strays():
    strays = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            comm, state = open("/proc/%s/stat" % pid).read().split()[1:3]
        except OSError:
            continue
        if comm == "(geckodriver)" and state != "Z":
            strays.append(int(pid))

    if strays:
        print("SELENIUM: killing %d stray geckodriver(s)" % len(strays))
        for pid in strays:
            try:
                os.kill(pid, 9)
            except OSError:
                pass  # already gone between scan and kill
        time.sleep(1)


def connect(reuse=True, port=2828):
    """Attach to the running Firefox and return the driver, or the one the session already holds.

    Precondition: Firefox is up with -marionette. A dead held session is replaced here; the returned driver
    is saved as the global `driver`.
    """
    # This is the only connection incantation; reattach() calls it too, so arguments and timeout ceilings
    # drift in one place only.
    driver = getattr(__main__, "driver", None) if reuse else None
    # Calling it again returns the held driver; two attaches never fight over one Marionette. reattach()
    # asks for a fresh one instead, which is how a dead session gets replaced.
    if isinstance(driver, WebDriver) and _alive(driver):
        print("SELENIUM: reusing the driver already attached")
    else:
        # The driver held after quit(), after its geckodriver died under it, or after its current window
        # was discarded is still a WebDriver instance; being an instance proves nothing. Probe it and
        # replace a dead session here rather than raising InvalidSessionId/ConnectionError/
        # NoSuchWindowException on the caller's next command.
        if isinstance(driver, WebDriver):
            print("SELENIUM: the held driver's session is dead, attaching anew")
        # Killing an attach can leave Firefox still holding that Marionette session, and NewSession then
        # times out; every fresh attach first kills stray geckodrivers. Firefox and marionette stay alive.
        _kill_strays()
        service_args = ["--connect-existing", "--marionette-port", str(port)]
        service = Service(executable_path=shutil.which("geckodriver"), service_args=service_args)
        driver = Firefox(service=service)
        print("SELENIUM: driver attaches to Marionette")
    # The session keeps whichever tab it landed on; a fresh attach may be on the page the user is reading,
    # and a reused driver was left wherever the last block put it. Neither opens a blank tab for nobody; a
    # snippet that loads a page asks common/navigate.py for a tab of its own.
    # A page-load ceiling keeps one stuck resource from wedging driver.get() and every command after it.
    # A reused driver may carry a timeout a snippet raised, so the ceilings are set every time.
    driver.set_page_load_timeout(30)
    driver.set_script_timeout(30)
    # about:* tabs yield no title/url; the state line must not be able to kill the attach.
    try:
        print("TAB: %r  %s" % (driver.title, driver.current_url))
    except NoSuchWindowException:
        print("TAB: session lost its window; run driver = reattach()")
    except Exception as e:
        print("TAB: (privileged) %s" % type(e).__name__)
    setattr(__main__, "driver", driver)
    return driver


def reattach(port=2828):
    """Attach a fresh session on `port` and return the driver, killing stray geckodrivers first."""
    # Stray geckodrivers make NewSession stall on "Session already started", and they survive SIGINT. The
    # strays are matched by process comm only, never cmdline; a tmux session's cmdline contains
    # "geckodriver", and pkill -f would take the browser down with it. Zombies are skipped; Firefox and
    # marionette stay alive.
    return connect(reuse=False, port=port)
