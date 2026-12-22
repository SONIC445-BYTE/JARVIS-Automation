"""
HTTP to services on THIS PC (the local Ollama), never through a proxy.

v3.24 review P1: `requests` honours HTTP_PROXY/HTTPS_PROXY from the
environment even for http://localhost unless NO_PROXY lists it. Hospital
networks often set such a proxy, so a dictation or a camera photo sent to
"localhost" Ollama could actually go to the proxy server. Passing explicit
None proxies disables that for these calls only. "all" must be listed too
(else ALL_PROXY fills the gap), and redirects are not followed, because
requests rebuilds proxies from the environment on a redirect (and a
307/308 would re-send the body, e.g. a photo, through the proxy).

`requests` is looked up at call time so tests that patch requests.post
still intercept these calls.
"""
from __future__ import annotations

NO_PROXIES = {"http": None, "https": None, "all": None}


def local_post(url, **kwargs):
    import requests
    kwargs["proxies"] = dict(NO_PROXIES)
    kwargs.setdefault("allow_redirects", False)
    return requests.post(url, **kwargs)


def local_get(url, **kwargs):
    import requests
    kwargs["proxies"] = dict(NO_PROXIES)
    kwargs.setdefault("allow_redirects", False)
    return requests.get(url, **kwargs)
