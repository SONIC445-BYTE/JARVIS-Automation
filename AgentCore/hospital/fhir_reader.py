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
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "::1")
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
    conditions: List[Dict[str, Any]] = field(default_factory=list)
    procedures: List[Dict[str, Any]] = field(default_factory=list)
    medications: List[Dict[str, Any]] = field(default_factory=list)
    practitioners: List[Dict[str, Any]] = field(default_factory=list)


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
        if (parsed.hostname or "").lower() not in self.allowed_hosts:
            raise RefusedRequest(f"host {parsed.hostname!r} is not on this PC's allowed list")

    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if method != "GET":
            raise RefusedRequest(f"{method} refused: this client only reads")
        url = path if path.startswith(("http://", "https://")) else f"{self.base_url}/{path.lstrip('/')}"
        self._check_url(url)
        self.requests_made.append(f"GET {path.split('?')[0].strip('/').split('/')[0]}")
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

    # -- reads ---------------------------------------------------------------
    def capability(self) -> Dict[str, Any]:
        return self._request("GET", "metadata")

    def find_patients(self, name: str, limit: int = 5) -> List[Dict[str, Any]]:
        return self._search("Patient", {"name": name}, limit)

    def patient(self, patient_id: str) -> Dict[str, Any]:
        return self._request("GET", f"Patient/{patient_id}")

    def latest_episode(self, patient_id: str) -> Optional[Episode]:
        """The patient's most recent stay with what the record says about it."""
        encounters = self._search("Encounter", {"subject": patient_id, "_sort": "-date"}, 50)
        stays = [e for e in encounters if not e.get("partOf")] or encounters
        if not stays:
            return None
        stays.sort(key=lambda e: (e.get("period") or {}).get("start", ""), reverse=True)
        stay = stays[0]
        practitioner_refs = {
            p.get("individual", {}).get("reference", "")
            for e in encounters for p in e.get("participant", [])
            if p.get("individual", {}).get("reference", "").startswith("Practitioner/")
        }
        practitioners = []
        for ref in sorted(practitioner_refs)[:5]:
            try:
                practitioners.append(self._request("GET", ref))
            except ReadFailed:
                pass
        return Episode(
            patient=self.patient(patient_id),
            encounter=stay,
            conditions=self._search("Condition", {"patient": patient_id}),
            procedures=self._optional_search("Procedure", {"patient": patient_id}),
            medications=self._optional_search("MedicationRequest", {"patient": patient_id}),
            practitioners=practitioners,
        )

    def _optional_search(self, resource: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Some FHIR servers don't offer every resource; treat 'not offered'
        as 'nothing recorded' only when the server says so (404/400)."""
        try:
            return self._search(resource, params)
        except ReadFailed as e:
            if "answered 404" in str(e) or "answered 400" in str(e):
                return []
            raise
