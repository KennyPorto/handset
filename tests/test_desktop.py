from handset import desktop


def test_starts_at_login_by_command_name(monkeypatch):
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert desktop.autostart_command() == ["handset", "--hidden"]


def test_an_appimage_starts_at_login_from_where_it_is(monkeypatch):
    monkeypatch.setenv("APPIMAGE", "/home/me/Apps/Handset-0.1.3-x86_64.AppImage")
    assert desktop.autostart_command() == ["/home/me/Apps/Handset-0.1.3-x86_64.AppImage",
                                           "--hidden"]
