from pathlib import Path

from cartouche.render import soffice


def test_explicit_path_wins(tmp_path: Path, monkeypatch):
    exe = tmp_path / "soffice"
    exe.write_text("")
    monkeypatch.setenv(soffice.ENV_VAR, "/nonexistent")
    assert soffice.find_soffice(exe) == exe


def test_env_var(tmp_path: Path, monkeypatch):
    exe = tmp_path / "soffice"
    exe.write_text("")
    monkeypatch.setenv(soffice.ENV_VAR, str(exe))
    assert soffice.find_soffice() == exe


def test_missing_explicit_returns_none(monkeypatch):
    monkeypatch.delenv(soffice.ENV_VAR, raising=False)
    assert soffice.find_soffice("/nonexistent/soffice") is None


def test_not_found(monkeypatch):
    monkeypatch.delenv(soffice.ENV_VAR, raising=False)
    monkeypatch.setattr(soffice.shutil, "which", lambda _: None)
    monkeypatch.setattr(soffice, "_candidates", lambda: [Path("/nonexistent/soffice")])
    assert soffice.find_soffice() is None
