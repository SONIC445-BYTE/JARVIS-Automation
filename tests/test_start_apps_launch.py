"""v3.24, review N1: every install type a desktop connector accepts as
"available" must also be one it can open."""
import platform
from unittest.mock import MagicMock, patch

import pytest

from platform_adapters import start_apps
from platform_adapters.telegram_desktop_adapter import TelegramDesktopAdapter
from platform_adapters.whatsapp_desktop_adapter import WhatsappDesktopAdapter

APPS = [
    {"Name": "Google Chrome", "AppID": "Chrome"},
    {"Name": "WhatsApp Web", "AppID": "Chrome._crx_hnpfjngllnobng"},
    {"Name": "WhatsApp", "AppID": "Chrome._crx_otherpwa"},
    {"Name": "WhatsApp Beta", "AppID": "5319275A.51895FA4EA97F_cv1g1gvanyjgm!App"},
    {"Name": "WhatsApp", "AppID": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"},
    {"Name": "Telegram Desktop", "AppID": "TelegramMessengerLLP.TelegramDesktop_t4vj0pshhgkwm!Telegram.TelegramDesktop.Store"},
]


class Backend:
    def __init__(self):
        self.calls = []

    def activate_window(self, *a, **k):
        return False

    def open_command(self, cmd):
        self.calls.append(cmd)
        return True


def test_find_skips_web_app_shortcuts_and_beta():
    assert start_apps.find_app_id([r"^WhatsApp$", r"\.WhatsAppDesktop_"], APPS) == "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"


def test_find_returns_none_when_only_web_shortcuts():
    assert start_apps.find_app_id([r"^WhatsApp$"], APPS[:3]) is None


def test_telegram_store_only_launches_via_start_menu():
    b = Backend()
    a = TelegramDesktopAdapter(logger=MagicMock(), backend=b)
    with patch("platform_adapters.telegram_desktop_adapter.os.path.isfile", return_value=False), \
            patch("platform_adapters.start_apps.list_start_apps", return_value=APPS):
        assert a.open_app() is True
    assert b.calls == [["explorer.exe", "shell:AppsFolder\\" + APPS[5]["AppID"]]]


def test_telegram_neither_install_fails_honestly():
    b = Backend()
    a = TelegramDesktopAdapter(logger=MagicMock(), backend=b)
    with patch("platform_adapters.telegram_desktop_adapter.os.path.isfile", return_value=False), \
            patch("platform_adapters.start_apps.list_start_apps", return_value=[]):
        assert a.open_app() is False
    assert b.calls == []


def test_whatsapp_classic_installer_launches_via_start_menu():
    b = Backend()
    a = WhatsappDesktopAdapter(logger=MagicMock(), backend=b)
    classic = [{"Name": "WhatsApp", "AppID": r"{6D809377-6AF0-444B-8957-A3773F02200E}\WhatsApp\WhatsApp.exe"}]
    with patch("platform_adapters.start_apps.list_start_apps", return_value=classic):
        assert a.open_app() is True
    assert "WhatsApp.exe" in b.calls[0][1]


def test_whatsapp_store_lookup_uses_exact_package_name():
    import inspect
    src = inspect.getsource(WhatsappDesktopAdapter._find_whatsapp_package_family_name)
    assert "-eq '5319275A.WhatsAppDesktop'" in src and "-like" not in src


@pytest.mark.skipif(platform.system() != "Windows", reason="Get-StartApps is Windows-only")
def test_get_start_apps_runs_on_real_windows():
    apps = start_apps.list_start_apps()
    assert isinstance(apps, list) and apps, "Get-StartApps returned nothing"
    assert all(a["AppID"] for a in apps)


def test_store_package_beats_same_named_shortcut():   # review L2
    apps = [{"Name": "WhatsApp", "AppID": "MSEdge._abc_webapp"},
            {"Name": "WhatsApp", "AppID": "SomeOther.WhatsAppLauncher"},
            {"Name": "WhatsApp", "AppID": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"}]
    assert start_apps.find_app_id([r"^5319275A\.WhatsAppDesktop_", r"^WhatsApp$"], apps) == apps[2]["AppID"]
