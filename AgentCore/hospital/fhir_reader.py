"""
Read-only access to a hospital system over FHIR R4 (Stage 1 item 2,
channel rows 13 and 22).

Learning target from the plan: Bahmni/OpenMRS, through OpenMRS's FHIR2
module (/openmrs/ws/fhir2/R4). The rules this module enforces by its own
structure, not by convention:

  * READ ONLY. The only request this client can make is an HTTP GET. There
    is no write method, and the single request path refuses any other verb.
    Writing to a clinical record is a T3 action gated by UNK-03' (liability)
    and is not built.
  * LOCAL ONLY. Requests go only to hosts the deployment has listed
    (default: this PC). Environment proxies are ignored, so patient data can
    never be routed through a proxy, and redirects are not followed.
  * NO SECRETS IN THE REPO. Credentials come from the environment
    (JARVIS_FHIR_USER / JARVIS_FHIR_PASSWORD) at run time.
  * Patient data is never logged here: only resource types and counts.

Configuration (environment):
  JARVIS_FHIR_BASE_URL      e.g. http://localhost:8080/openmrs/ws/fhir2/R4
  JARVIS_FHIR_ALLOWED_HOSTS comma list; default "localhost,127.0.0.1,::1"
  JARVIS_FHIR_USER, JARVIS_FHIR_PASSWORD
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "::1")
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_TIMEOUT_S = 15


class NotConfigured(RuntimeError):
    """No hospital system is connected on this PC."""


class RefusedRequest(RuntimeError):
    """The request breaks a rule of this module (not GET, or not an allowed host)."""


class ReadFailed(RuntimeError):
    """The hospital system could not be read (down, refused, bad answer)."""


@dataclass
class Episode:
    """One stay (an OpenMRS visit, a FHIR Encounter without partOf) and what
    the record holds about it. Built only from what was read; nothing is
    inferred or filled in."""
    patient: Dict[str, Any]
    encounter: Dict[str, Any]
    # Only items LINKED to this stay (review F-1: an old admission's
    # diagnosis must never make this stay look complete).
    conditions: List[Dict[str, Any]] = field(default_factory=list)
    procedures: List[Dict[str, Any]] = field(default_factory=list)
    medications: List[Dict[str, Any]] = field(default_factory=list)
    practitioners: List[Dict[str, Any]] = field(default_factory=list)
    # How many of the patient's items exist but are not linked to any
    # encounter of this stay (so the validator can say "check", not "ok").
    unlinked: Dict[str, int] = field(default_factory=dict)


class ReadOnlyFHIRClient:
    def __init__(self, base_url: Optional[str] = None, user: Optional[str] = None,
                 password: Optional[str] = None, allowed_hosts: Optional[List[str]] = None, session=None):
        self.base_url = (base_url or os.environ.get("JARVIS_FHIR_BASE_URL", "")).rstrip("/")
        if not self.base_url:
            raise NotConfigured("no hospital system is connected")
        hosts = allowed_hosts
        if hosts is None:
            env = os.environ.get("JARVIS_FHIR_ALLOWED_HOSTS", "")
            hosts = [h.strip().lower() for h in env.split(",") if h.strip()] or list(DEFAULT_ALLOWED_HOSTS)
        self.allowed_hosts = {h.lower() for h in hosts}
        self._check_url(self.base_url)
        self._auth = None
        user = user if user is not None else os.environ.get("JARVIS_FHIR_USER")
        password = password if password is not None else os.environ.get("JARVIS_FHIR_PASSWORD")
        if user:
            self._auth = (user, password or "")
        if session is None:
            import requests
            session = requests.Session()
            session.trust_env = False  # never route patient data through an environment proxy
        self._session = session
        self.requests_made: List[str] = []  # "GET <ResourceType>" only; for tests and the audit

    # -- the single request path ------------------------------------------------
    def _check_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise RefusedRequest(f"not an http(s) address: {parsed.scheme or '?'}")
        host = (parsed.hostname or "").lower()
        if host not in self.allowed_hosts:
            raise RefusedRequest(f"host {parsed.hostname!r} is not on this PC's allowed list")
        if parsed.scheme != "https" and host not in _LOOPBACK:
            # Review: the sign-in would cross the network unencrypted.
            raise RefusedRequest("a hospital system off this PC must use https")

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None, what: str = "") -> Dict[str, Any]:
        if method != "GET":
            raise RefusedRequest(f"{method} refused: this client only reads")
        url = path if path.startswith(("http://", "https://")) else f"{self.base_url}/{path.lstrip('/')}"
        self._check_url(url)
        self.requests_made.append(f"GET {what or path.split('?')[0].strip('/').split('/')[0]}")
        try:
            resp = self._session.request("GET", url, params=params, auth=self._auth, timeout=_TIMEOUT_S,
                                         allow_redirects=False, headers={"Accept": "application/fhir+json"})
        except Exception as e:
            raise ReadFailed(f"could not reach the hospital system ({type(e).__name__})") from None
        if resp.status_code in (401, 403):
            raise ReadFailed("the hospital system refused the sign-in")
        if resp.status_code != 200:
            raise ReadFailed(f"the hospital system answered {resp.status_code}")
        try:
            return resp.json()
        except ValueError:
            raise ReadFailed("the hospital system's answer was not FHIR JSON") from None

    def _search(self, resource: str, params: Dict[str, Any], limit: int = 50) -> List[Dict[str, Any]]:
        bundle = self._request("GET", resource, params=dict(params, _count=min(limit, 50)))
        if bundle.get("resourceType") != "Bundle":
            raise ReadFailed("expected a FHIR Bundle")
        return [e["resource"] for e in bundle.get("entry", []) if "resource" in e][:limit]

    def pages(self, resource: str, params: Dict[str, Any], most: int) -> List[Dict[str, Any]]:
        """Up to `most` of them, each once, page after page. The next page's address comes
        from the server's answer, so it may only be a page of this same system."""
        out: Dict[Any, Dict[str, Any]] = {}
        base, asked = urlparse(self.base_url), set()
        bundle = self._request("GET", resource, params=dict(params, _count=50))
        while True:
            if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
                raise ReadFailed("expected a FHIR Bundle")
            for e in bundle.get("entry", []) or []:
                r = e.get("resource") if isinstance(e, dict) else None
                if isinstance(r, dict):
                    out.setdefault(r.get("id") or len(out), r)  # a list that grows while it is read shows one twice
            further = next((link.get("url", "") for link in bundle.get("link", []) or [] if isinstance(link, dict) and link.get("relation") == "next"), "")
            if not further or len(out) >= most:
                return list(out.values())[:most]
            page = urlparse(further)
            path = unquote(page.path)
            if (path.rstrip("/") != base.path and not path.startswith(base.path + "/")) or re.search(r"[%;\\]|/\.\.", path):  # "..;" is ".." for some servers
                raise ReadFailed("the next page is not in the same hospital system")
            where = f"{base.scheme}://{base.netloc}{page.path}?{page.query}"
            if where in asked or len(asked) >= 100:
                raise ReadFailed("its pages don't come to an end")
            asked.add(where)
            bundle = self._request("GET", where, what=resource)

    # -- reads ---------------------------------------------------------------
    def capability(self) -> Dict[str, Any]:
        return self._request("GET", "metadata")

    def find_patients(self, name: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Patients whose FULL name is exactly what was said (review F-2):
        FHIR's name search is partial, so "Ram" would match "Ramesh Kumar"."""
        wanted = " ".join(name.lower().split())
        found = self._search("Patient", {"name": name}, 20)

        def full_names(p):
            for n in p.get("name", []) or []:
                parts = list(n.get("given", []) or []) + ([n["family"]] if n.get("family") else [])
                yield " ".join(" ".join(parts).lower().split())
                if n.get("text"):
                    yield " ".join(n["text"].lower().split())
        return [p for p in found if wanted in set(full_names(p))][:limit]

    def find_by_identifier(self, identifier: str) -> List[Dict[str, Any]]:
        return self._search("Patient", {"identifier": identifier}, 5)

    def patient(self, patient_id: str) -> Dict[str, Any]:
        return self._request("GET", f"Patient/{patient_id}")

    def encounter(self, encounter_id: str) -> Dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", encounter_id or ""):  # FHIR's own rule for an ID
            raise RefusedRequest("that is not the ID of a stay")
        return self._request("GET", f"Encounter/{encounter_id}")

    def latest_episode(self, patient_id: str) -> Optional[Episode]:
        """The patient's most recent stay with what the record says about it."""
        encounters = self._search("Encounter", {"subject": patient_id, "_sort": "-date"}, 50)
        stays = [e for e in encounters if not e.get("partOf")] or encounters
        if not stays:
            return None
        stays.sort(key=lambda e: (e.get("period") or {}).get("start", ""), reverse=True)
        stay = stays[0]
        stay_id = stay.get("id", "")
        in_stay = [e for e in encounters
                   if e.get("id") == stay_id or (e.get("partOf") or {}).get("reference", "").split("/")[-1] == stay_id]
        stay_ids = {e.get("id") for e in in_stay}
        practitioner_refs = {
            p.get("individual", {}).get("reference", "")
            for e in in_stay for p in e.get("participant", [])
            if p.get("individual", {}).get("reference", "").startswith("Practitioner/")
        }
        practitioners = []
        for ref in sorted(practitioner_refs)[:5]:
            try:
                practitioners.append(self._request("GET", ref))
            except ReadFailed:
                pass
        def linked(items):
            mine = [i for i in items
                    if (i.get("encounter") or {}).get("reference", "").split("/")[-1] in stay_ids]
            return mine, len(items) - len(mine)

        conditions, c_other = linked(self._search("Condition", {"patient": patient_id}))
        procedures, p_other = linked(self._optional_search("Procedure", {"patient": patient_id}))
        medications, m_other = linked(self._optional_search("MedicationRequest", {"patient": patient_id}))
        return Episode(
            patient=self.patient(patient_id),
            encounter=stay,
            conditions=conditions,
            procedures=procedures,
            medications=medications,
            practitioners=practitioners,
            unlinked={"conditions": c_other, "procedures": p_other, "medications": m_other},
        )

    def optional(self, resource: str, params: Dict[str, Any], most: int = 500) -> Optional[List[Dict[str, Any]]]:
        """All of them, or None where the server doesn't offer this kind: that is not "none"."""
        try:
            return self.pages(resource, params, most)
        except ReadFailed as e:
            if "answered 404" in str(e) or "answered 400" in str(e):
                return None
            raise

    def _optional_search(self, resource: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Some FHIR servers don't offer every resource; treat 'not offered'
        as 'nothing recorded' only when the server says so (404/400)."""
        try:
            return self._search(resource, params)
        except ReadFailed as e:
            if "answered 404" in str(e) or "answered 400" in str(e):
                return []
            raise
