"""Load GitLab pages past the Anubis proof-of-work challenge."""

exec(open("snippets/common/navigate.py").read())

GITLAB_DEFAULT_HOST = "gitlab.archlinux.org"

_GITLAB_READY_JS = """
(function() {
  if (document.readyState !== 'complete') return false;
  if (document.querySelector('#anubis_challenge, #anubis_version')) return false;
  const title = document.title || '';
  if (/not a bot|正在确认|Anubis/i.test(title)) return false;
  const body = document.body ? document.body.innerText : '';
  if (body.length < 1200 && /Anubis|正在确认你是不是机器人|Making sure you.re not a bot/i.test(body)) return false;
  return true;
})()
"""


def gitlab_wait_ready(driver, timeout=90):
    """True once the Anubis challenge is gone and document.readyState is complete; False on timeout.

    Anubis localizes its challenge, so checks DOM markers and short challenge text as well as the title.
    """
    return wait_js(driver, _GITLAB_READY_JS, timeout=timeout, tick=1)


def gitlab_goto(driver, url, timeout=90):
    """Navigate the GitLab tab to url, absorb Anubis, and return True once the real page is ready.

    Prints the stuck URL and returns False on timeout.
    """
    # goto() can return while a proof-of-work page is still showing; wait for the challenge markers to
    # disappear before callers read the DOM.
    goto(driver, url)
    ok = gitlab_wait_ready(driver, timeout=timeout)
    if not ok:
        print("GITLAB: still waiting past Anubis at", driver.current_url)
    return ok
