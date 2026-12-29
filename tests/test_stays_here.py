"""Patient work and what is on the screen never leave this PC (task 3, blueprint 3.7b)."""
import ast
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import jarvis
from AgentCore import local_http, stays_here
from AgentCore.own_files import ROOT
from AgentCore.stays_here import FROM_HERE, PATIENT, SAID, StaysHere, why_not

ABOUT_A_PATIENT = """what antibiotic for my patient with pneumonia|bed 4 potassium|ward two discharge|the patient in cabin 3 has fever
rahul's potassium is 6 what does it mean|latest news on his x-ray report|45 year old male with chest pain what is the diagnosis
mr das biopsy result meaning|UHID 4471029|date of birth 12/03/1961|patient has breathlessness since three days|patient ka potassium kitna hai
মাথাব্যথা রোগীর ওষুধ|मरीज का इलाज|call 9830012345 about her surgery|what is priya’s blood group|icu 2 ventilator settings|token number 5 prescription
6 month old baby with seizure|the old patient from yesterday|1234 5678 9012|BED FOUR   sodium|she is afebrile now|keep him nil by mouth
patient rahul das creatinine 6|a patient named rahul das with hiv|bed thirteen potassium|a tweet saying a patient named rahul das has leprosy|4 number bed potassium
fourth bed potassium 6|bed-4 potassium|token 5 prescription|rahul das 45 male creatinine 6|pt rahul das creatinine|a patient in my ward with rash|uhid mh 4471029
bed twenty two sodium|bed ninety-nine|the patient has fever|patient's potassium|a patient called anil|patient id 4471|these patients need dialysis|rahul's operation
patient complains of pain|patient 4471|her results|patient has|45/m chest pain diagnosis|the patient in icu
inpatient rahul das dialysis|a patient with hiv named rahul das|no 4 bed potassium|the patient for tomorrow|patients called rahul and amit""".replace("\n", "|").split("|")
GENERAL = """pneumonia treatment guideline 2026|how to examine a patient with ascites|alzheimer's medication new trial|weather in kolkata|arijit singh songs
toys for 5 year old boy|apollo hospital number kolkata|best patient monitor brand|patients rights in india|bed 4 by 6 feet|mr bean cartoon|what's sugar made of
today's report on cricket|ram 16gb laptop|how does insulin work|india's gdp report|symptoms of dengue|dr sen clinic timing|room 12 hotel booking
he won the match|newton's laws|bp machine price|ward round tips for interns
approach to the patient with shortness of breath|the patient with ascites|history taking of the patient|how to examine the patient|covid's symptoms|infosys's results
kolkata's temperature today|ward 5 kolkata municipality|asha bhosle songs|how to be patient|be patient quotes|the english patient movie|pt inr normal value meaning
patients with diabetes diet chart|three bed flat in kolkata|token 5 bitcoin|patient monitor price|first bed rest then exercise|approach to a patient with jaundice
outpatient department near me|inpatient care meaning""".replace("\n", "|").split("|")


@pytest.mark.parametrize("text", ABOUT_A_PATIENT)
def test_words_about_a_patient_stay(text):
    assert why_not(text, SAID) == PATIENT


@pytest.mark.parametrize("text", GENERAL + ["", None])
def test_general_words_may_go(text):
    assert why_not(text, SAID) == ""


@pytest.mark.parametrize("source", ["screen", "file", "note", "message", "record", "camera", "memory", "list", "", None, "SAID", "unknown"])
def test_only_what_the_person_said_may_go(source):
    """Whatever the words are: a lookup, not a judgement."""
    assert why_not("the weather in kolkata", source) == FROM_HERE
    with pytest.raises(StaysHere):
        stays_here.check("the weather in kolkata", source)


def test_the_source_has_to_be_named():
    with pytest.raises(TypeError):
        why_not("the weather in kolkata")


def test_names_on_the_patient_list(tmp_path, monkeypatch):
    from AgentCore.hospital import opd_queue
    monkeypatch.setattr(opd_queue, "folder", lambda: tmp_path / "opd")
    assert why_not("anil ghosh kidney failure", SAID) == ""  # the limit: nobody of that name is known
    (tmp_path / "opd").mkdir()
    monkeypatch.setattr(opd_queue.OpdQueue, "patients", lambda self: [{"token": 1, "name": "Anil  Ghosh"}])
    for held in ("anil ghosh kidney failure", "Anil Ghosh facebook", "anil creatinine", "ghosh and pneumonia"):
        assert why_not(held, SAID) == PATIENT
    monkeypatch.setattr(opd_queue.OpdQueue, "patients", lambda self: [{"token": 1, "name": "Anil  Ghosh"}, {"token": 2, "name": "Gita"}])
    assert why_not("bhagavad gita quotes", SAID) == "" and why_not("gita creatinine", SAID) == PATIENT  # one word alone is no person
    assert why_not("anil kapoor films", SAID) == "" and why_not("gilanil creatinine kit", SAID) == ""
    monkeypatch.setattr(opd_queue.OpdQueue, "patients", mock.Mock(side_effect=ValueError))
    assert why_not("weather in kolkata", SAID) == stays_here.LIST_UNREADABLE


# -- every way out ----------------------------------------------------------
#: Files that can use the network, and what stands in front of the words. A new file fails the test
#: below until somebody puts the gate in front of it and writes it down here.
WAYS_OUT = {
    "AgentCore/local_http.py": "only this PC, and none of Ollama's online models",
    "AgentCore/skills/vision.py": "the gate, for the words of a picture; photos go through local_http",
    "AgentCore/skills/weather.py": "the gate, for the name of the place",
    "AgentCore/rhinal_mcp_client.py": "the gate, for every word of every order",
    "AgentCore/knowledge/provider_chain.py": "the gate; the fetchers below are only called from there",
    "AgentCore/knowledge/serpapi_fetcher.py": "called by provider_chain",
    "AgentCore/knowledge/serper_fetcher.py": "called by provider_chain",
    "AgentCore/knowledge/serp_fetcher.py": "called by provider_chain",
    "AgentCore/knowledge/source_adapter.py": "opens pages that a search found; sends no words",
    "AgentCore/knowledge/robots_guard.py": "reads a site's robots.txt; sends no words",
    "AgentCore/knowledge/network_guard.py": "asks whether there is internet; sends no words",
    "AgentCore/rag_engine.py": "the gate, before the look-up and before Wikipedia",
    "platform_adapters/adapter_base.py": "for_the_web and open_url_verified are the gate for web addresses",
    "platform_adapters/youtube_adapter.py": "for_the_web",
    "platform_adapters/browser_adapter.py": "for_the_web for a search; an address is opened as it was said",
    "platform_adapters/browser_automation.py": "a browser window; its addresses come from the connectors",
    "platform_adapters/whatsapp_desktop_adapter.py": "a message to a person, prepared, never sent alone",
    "platform_adapters/gmail_browser_adapter.py": "a message to a person, prepared, never sent alone",
    "AgentCore/remote/telegram.py": "fixed sentences, the weather, and the phone's own words back to it (remote/gate.py)",
    "AgentCore/hospital/fhir_reader.py": "reads from the hospital's own server",
    "AgentCore/vocabulary.py": "fetches the word list; sends no words",
    "AgentCore/model_scanner/scanner.py": "fetches a list of models; sends no words",
    "WakeService/whisper_ear.py": "fetches the ear's files; sends no words",
    "WakeService/wake_detector.py": "fetches the ear's files; sends no words",
    "WakeService/local_stt.py": "fetches the ear's files; sends no words",
}
_NETWORK = set("requests httpx aiohttp http socket smtplib ftplib websocket websockets paramiko wikipedia openai anthropic google ollama "
               "selenium undetected_chromedriver playwright mcp edge_tts gtts speech_recognition urllib urllib3 webbrowser".split())


_TAKES_APART = {f"urllib.parse.{n}" for n in ("urlparse", "urlsplit", "urljoin", "unquote", "unquote_plus", "parse_qs")}


def _uses_the_network(path) -> bool:
    """By its imports, however they are written. It can't see an address opened through somebody else's function."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8", errors="replace"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return any(n.split(".")[0] in _NETWORK for n in names - _TAKES_APART)


def test_every_way_out_is_known():
    found = set()
    for folder in ("AgentCore", "platform_adapters", "WakeService"):
        for p in (ROOT / folder).rglob("*.py"):
            name = p.relative_to(ROOT).as_posix()
            if "/tests/" not in name and "/level6/" not in name and _uses_the_network(p):
                found.add(name)
    for p in ROOT.glob("*.py"):
        if _uses_the_network(p):
            found.add(p.name)
    assert found - set(WAYS_OUT) == set(), "a new way out: put stays_here in front of it, then write it into WAYS_OUT"
    assert {w for w in WAYS_OUT if not (ROOT / w).exists()} == set()


def test_searches_and_posts_go_through_the_gate():
    for p in (ROOT / "platform_adapters").glob("*_adapter.py"):
        if "urllib.parse.quote" in p.read_text(encoding="utf-8"):
            assert p.name in ("whatsapp_desktop_adapter.py", "gmail_browser_adapter.py"), p.name


def test_no_web_page_is_opened_with_a_patient_in_its_address():
    """Also from a connector that builds the address without for_the_web."""
    from platform_adapters.google_adapter import GoogleAdapter
    opened = []
    google = GoogleAdapter(mock.Mock(), dry_run=False, backend=SimpleNamespace(open_url_in_chrome=lambda url: opened.append(url)))
    for url in ("https://x.test/s?q=my%20patient%20in%20bed%204", "https://x.test/s?a=1&q=patient+rahul+creatinine#x"):
        with pytest.raises(StaysHere):
            google.open_url_verified(url)
    google.open_url_verified("https://x.test/s?q=pneumonia+guideline")
    assert opened == ["https://x.test/s?q=pneumonia+guideline"]


@pytest.mark.parametrize("key, action", [("google", "send_message"), ("amazon", "send_message"), ("youtube", "send_message"), ("youtube", "play"),
                                         ("spotify", "send_message"), ("spotify", "play"), ("twitter", "send_message"), ("browser", "send_message")])
def test_no_website_gets_words_about_a_patient(key, action, monkeypatch):
    from AgentCore.ui_executor import ExecutionStatus, UIExecutor
    from platform_adapters.registry import create_default_adapters
    adapters = create_default_adapters(mock.Mock(), dry_run=False)
    adapter = next(a for k, a in adapters.items() if k.split("_")[0] == key)
    opened = []
    for name in ("_navigate", "open_url_verified"):
        if hasattr(adapter, name):
            monkeypatch.setattr(adapter, name, lambda url, *a, **k: opened.append(url) or True)
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: opened.append(url) or True)
    monkeypatch.setattr("requests.get", lambda url, *a, **k: opened.append(url) or SimpleNamespace(text=""))
    run = UIExecutor.__new__(UIExecutor)
    run._adapters = {key: adapter}

    def order(words):
        return run._execute_intent_inner(SimpleNamespace(adapter=key, action=action, target=words, message=words, meta={}, source_text=words))
    result = order("my patient in bed 4 potassium")
    assert (result.status, result.error, opened) == (ExecutionStatus.PERMISSION_DENIED, PATIENT, [])
    order("arijit singh")
    assert any("arijit" in u for u in opened)


def test_a_look_up_about_a_patient_reaches_nothing(monkeypatch):
    from AgentCore import rag_engine
    from AgentCore.knowledge import provider_chain
    rag = rag_engine.RAGEngine.__new__(rag_engine.RAGEngine)
    rag.kb, rag.llm = SimpleNamespace(get_context=lambda q: ""), mock.Mock()
    monkeypatch.setattr("AgentCore.knowledge_classifier.is_time_sensitive", lambda q: True)
    monkeypatch.setattr("AgentCore.knowledge.resolve_knowledge", lambda *a, **k: pytest.fail("looked up"))
    monkeypatch.setitem(__import__("sys").modules, "wikipedia", SimpleNamespace(search=lambda *a, **k: pytest.fail("Wikipedia")))
    assert rag.query("latest on my patient's potassium").text == PATIENT
    rag.llm.generate.assert_not_called()
    for name in ("fetch_serpapi", "fetch_serper", "_fetch_browser"):
        monkeypatch.setattr(provider_chain, name, lambda *a, **k: pytest.fail("sent"))
    with pytest.raises(StaysHere):
        provider_chain.fetch_with_fallback("bed 4 potassium", notify=lambda s: pytest.fail(s))


def test_picture_and_weather(monkeypatch):
    from AgentCore.skills import vision, weather
    monkeypatch.setenv("JARVIS_IMAGE_API_URL", "https://x.test/v1")
    monkeypatch.setenv("JARVIS_IMAGE_API_KEY", "k")
    monkeypatch.setattr("requests.post", lambda *a, **k: pytest.fail("sent"))
    skill = next(s for s in vision.make_skills() if s.name == "image_generation")
    m = re.match(r"draw a picture of (?P<prompt>.+)", "draw a picture of my patient in bed 4")
    out = skill.handler(m, m.string) if hasattr(skill, "handler") else skill.run(m, m.string)
    assert not out.ok and out.text == PATIENT
    assert weather.get_weather("bed 4 potassium", http=lambda *a: pytest.fail("sent")).text == PATIENT


def test_rhinal(monkeypatch, tmp_path):
    from AgentCore import rhinal_mcp_client as r
    client = r.RhinalMCPClient(r.RhinalConfig(server_path=str(tmp_path / "x.js"), base_url="https://x.test", api_key="k"))
    for order in (lambda: client.capture("my patient in bed 4 has sepsis"), lambda: client.recall("bed 4 potassium"), lambda: client.ask_vault("his x-ray report")):
        with pytest.raises(StaysHere):
            order()
    with pytest.raises(r.RhinalCallError):  # general words go on to the (missing) server
        client.capture("read more about sepsis bundles")
    monkeypatch.setattr(r, "RhinalMCPClient", lambda *a, **k: client)
    seen = []
    monkeypatch.setattr(jarvis.boundary_ledger, "record", lambda outcome, **k: seen.append((outcome, k["reason_code"])))
    assert PATIENT in jarvis.handle_rhinal_capture("remember that my patient in bed 4 has sepsis", "my patient in bed 4 has sepsis")
    assert PATIENT in jarvis.handle_rhinal_other("rhinal_recall", "recall bed 4 potassium", {"rhinal_text": "bed 4 potassium"})
    assert seen == [(jarvis.boundary_ledger.REFUSED, "patient_stays_here")] * 2


# -- the AI model on this PC -------------------------------------------------
@pytest.mark.parametrize("name, away", [("gpt-oss:120b-cloud", True), ("qwen3.5:cloud", True), ("Kimi-K2:CLOUD", True), ("tinyllama", False),
                                        ("tinyllama:latest", False), ("cloudy:7b", False), ("nubecloud:7b", False), ("", False)])
def test_ollamas_online_models_are_not_on_this_pc(name, away):
    assert local_http.in_the_cloud(name) is away
    with mock.patch("requests.post") as post:
        if away:
            with pytest.raises(PermissionError):
                local_http.local_post("http://localhost:11434/api/chat", json={"model": name})
        else:
            local_http.local_post("http://localhost:11434/api/chat", json={"model": name})
        assert post.called is not away


@pytest.mark.parametrize("url", ["https://ollama.com/api/chat", "http://192.168.1.20:11434", "http://localhost.evil.com", "http://127.0.0.1.evil.com", "http://localhost@evil.com"])
def test_local_means_this_pc(url):
    with mock.patch("requests.post") as post, mock.patch("requests.get") as get:
        for call in (local_http.local_post, local_http.local_get):
            with pytest.raises(PermissionError):
                call(url)
        assert not post.called and not get.called


LIST = "NAME                  ID              SIZE      MODIFIED\n"


@pytest.mark.parametrize("rows, there, model", [
    ("gpt-oss:120b-cloud    569662207105    -         2 days ago\n", False, None),
    ("my-helper:latest      569662207105    -         2 days ago\n", False, None),  # an online model under another name
    ("gpt-oss:120b-cloud    569662207105    -         2 days ago\nqwen3:4b    359d7dd4bcda    2.6 GB    1 day ago\n", True, "qwen3:4b"),
    ("llama3:cloud    569662207105    -         2 days ago\ntinyllama:latest    2644915ede35    637 MB    1 day ago\n", True, "tinyllama")])
def test_jarvis_never_picks_an_online_model(monkeypatch, rows, there, model):
    from AgentCore import llm_engine
    monkeypatch.setattr(llm_engine.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=LIST + rows))
    engine = llm_engine.LLMEngine()
    assert engine.is_available() is there and (model is None or engine.model == model)


def test_the_camera_never_picks_an_online_model(monkeypatch):
    from AgentCore.skills.vision import LocalVision
    tags = [{"name": "qwen3-vl:235b-cloud"}, {"name": "llava-mine:latest", "remote_host": "https://ollama.com:443"}, {"name": "moondream:latest"}]
    monkeypatch.setattr("requests.get", lambda *a, **k: SimpleNamespace(json=lambda: {"models": tags}))
    assert LocalVision().pick_model() == "moondream:latest"
    monkeypatch.setenv("JARVIS_VISION_MODEL", "qwen3-vl:235b-cloud")
    assert LocalVision().pick_model() is None
    tags[:] = [{"name": "llava:latest", "remote_model": "x"}, {"name": "llava:7b"}]
    monkeypatch.setenv("JARVIS_VISION_MODEL", "llava")
    assert LocalVision().pick_model() == "llava:7b"  # never the bare name: Ollama reads it as llava:latest


def test_a_refusal_is_not_called_a_failure(monkeypatch):
    assert jarvis._told(SimpleNamespace(success=False, message=PATIENT)) == PATIENT
    assert jarvis._told(SimpleNamespace(success=False, message="x")) == "Failed: x"
    seen = []
    monkeypatch.setattr(jarvis, "_ledger", lambda outcome, *a, **k: seen.append((outcome, k["reason_code"])))
    jarvis._skill_failed("draw it", "image_generation", SimpleNamespace(text=PATIENT))
    jarvis._skill_failed("draw it", "image_generation", SimpleNamespace(text="The image service failed."))
    assert seen == [(jarvis.boundary_ledger.REFUSED, "patient_stays_here"), (jarvis.boundary_ledger.FAILED, "skill_failed")]
    assert {PATIENT, FROM_HERE, stays_here.LIST_UNREADABLE} == set(stays_here.SENTENCES)
