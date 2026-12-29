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

import re
from urllib.parse import urlsplit

NO_PROXIES = {"http": None, "https": None, "all": None}


def in_the_cloud(model: str) -> bool:
    """Ollama also offers models that run on ITS computers, through the same address on this PC:
    "gpt-oss:120b-cloud", "qwen3.5:cloud"."""
    return re.search(r"(?:^|[:/-])cloud$", str(model or "").strip().lower()) is not None


def _this_pc_only(url, body=None) -> None:
    host = (urlsplit(url).hostname or "").lower()
    if host != "localhost" and not re.fullmatch(r"127(?:\.\d{1,3}){3}|::1", host):
        raise PermissionError(f"{host} is not this PC")
    if isinstance(body, dict) and in_the_cloud(body.get("model", "")):
        raise PermissionError(f"the model {body['model']} runs on Ollama's computers, not on this PC")


def local_post(url, **kwargs):
    import requests
    _this_pc_only(url, kwargs.get("json"))
    kwargs["proxies"] = dict(NO_PROXIES)
    kwargs.setdefault("allow_redirects", False)
    return requests.post(url, **kwargs)


def local_get(url, **kwargs):
    import requests
    _this_pc_only(url)
    kwargs["proxies"] = dict(NO_PROXIES)
    kwargs.setdefault("allow_redirects", False)
    return requests.get(url, **kwargs)
