"""D25: whether a connector can run is decided by its declared
INSTALL_REQUIREMENT, matched against real Windows app names -- not by the
speech aliases as substrings. Names below are real, copied from the Windows
CI availability report (run 50586447567) and from Store package names."""
from AgentCore.command_router import CommandRouter
from platform_adapters.availability import AvailabilityChecker
from platform_adapters.browser_adapter import BrowserAdapter
from platform_adapters.calculator_adapter import CalculatorAdapter
from platform_adapters.gmail_browser_adapter import GmailBrowserAdapter
from platform_adapters.telegram_desktop_adapter import TelegramDesktopAdapter
from platform_adapters.whatsapp_desktop_adapter import WhatsappDesktopAdapter
from platform_adapters.whatsapp_web_adapter import WhatsAppWebAdapter
from platform_adapters.youtube_adapter import YouTubeAdapter

DOTNET_ONLY = [
    "Microsoft.NETCore.App.Runtime.browser-wasm (x64)",
    "Microsoft .NET Workload browser-wasm",
    "Microsoft Edge WebView2 Runtime",
    "Google Update Helper",
]
WITH_CHROME = DOTNET_ONLY + ["Google Chrome"]
EDGE_ONLY = DOTNET_ONLY + ["Microsoft Edge", "Microsoft.MicrosoftEdge.Stable"]


def test_browser_wasm_no_longer_counts_as_a_browser():
    # The D25 false positive: "browser" alias substring-matched .NET runtimes.
    assert not AvailabilityChecker(installed_apps=DOTNET_ONLY).is_available(BrowserAdapter)


def test_chrome_connectors_need_real_chrome():
    assert AvailabilityChecker(installed_apps=WITH_CHROME).is_available(BrowserAdapter)
    assert not AvailabilityChecker(installed_apps=EDGE_ONLY).is_available(BrowserAdapter)


def test_youtube_resolves_when_chrome_is_present():
    # Before D25 "youtube" matched no installed app name and read as
    # not installed on a PC that has Chrome.
    assert AvailabilityChecker(installed_apps=WITH_CHROME).is_available(YouTubeAdapter)


def test_gmail_works_with_any_browser_including_edge_only():
    assert AvailabilityChecker(installed_apps=EDGE_ONLY).is_available(GmailBrowserAdapter)
    assert not AvailabilityChecker(installed_apps=DOTNET_ONLY).is_available(GmailBrowserAdapter)


def test_builtin_windows_apps_are_always_available():
    assert AvailabilityChecker(installed_apps=[]).is_available(CalculatorAdapter)


def test_desktop_apps_match_registry_or_store_names_only():
    yes_wa = AvailabilityChecker(installed_apps=["5319275A.WhatsAppDesktop"])
    yes_wa2 = AvailabilityChecker(installed_apps=["WhatsApp"])
    no_wa = AvailabilityChecker(installed_apps=["WhatsApp Web Helper Extension"])
    assert yes_wa.is_available(WhatsappDesktopAdapter)
    assert yes_wa2.is_available(WhatsappDesktopAdapter)
    assert not no_wa.is_available(WhatsappDesktopAdapter)
    assert AvailabilityChecker(installed_apps=["Telegram Desktop"]).is_available(TelegramDesktopAdapter)
    assert AvailabilityChecker(installed_apps=["TelegramMessengerLLP.TelegramDesktop"]).is_available(TelegramDesktopAdapter)
    assert not AvailabilityChecker(installed_apps=["Telegram Bot SDK"]).is_available(TelegramDesktopAdapter)


def test_playwright_connectors_follow_the_playwright_browser_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    checker = AvailabilityChecker(installed_apps=[])
    assert not checker.is_available(WhatsAppWebAdapter)
    (tmp_path / "chromium-1200").mkdir()
    assert checker.is_available(WhatsAppWebAdapter)


def test_every_live_connector_declares_a_requirement():
    for key, cls in CommandRouter()._adapter_classes.items():
        req = cls.INSTALL_REQUIREMENT
        assert req and req[0] in ("builtin", "playwright", "app"), key


def test_undeclared_connector_falls_back_to_the_legacy_alias_check():
    class Legacy:
        PLATFORM_ALIASES = ["netflix"]
        INSTALL_REQUIREMENT = None
    assert AvailabilityChecker(installed_apps=["Netflix"]).is_available(Legacy)
    assert not AvailabilityChecker(installed_apps=[]).is_available(Legacy)


def test_patterns_are_anchored_not_substrings():
    checker = AvailabilityChecker(installed_apps=["Not Google Chrome Helper"])
    assert not checker.matches_any([r"^Google Chrome$"])
