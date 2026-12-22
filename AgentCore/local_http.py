"""
HTTP to services on THIS PC (the local Ollama), never through a proxy.

v3.24 review P1: `requests` honours HTTP_PROXY/HTTPS_PROXY from the
environment even for http://localhost unless NO_PROXY lists it. Hospital
networks often set such a proxy, so a dictation or a camera photo sent to
"localhost" Ollama could actually go to the proxy server. Passing explicit
None proxies disables that for these calls only.

`requests` is looked up at call time so tests that patch requests.post
still intercept these calls.
"""
from __future__ import annotations

NO_PROXIES = {"http": None, "https": None}


def local_post(url, **kwargs):
    import requests
    kwargs["proxies"] = NO_PROXIES
    return requests.post(url, **kwargs)


def local_get(url, **kwargs):
    import requests
    kwargs["proxies"] = NO_PROXIES
    return requests.get(url, **kwargs)
