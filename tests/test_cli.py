import pytest

from cartouche import __version__
from cartouche.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_doctor(capsys):
    assert main(["doctor"]) == 0
    assert "LibreOffice:" in capsys.readouterr().out
