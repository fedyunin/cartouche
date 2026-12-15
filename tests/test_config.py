import tomllib

import pytest

from cartouche.cli import main
from cartouche.config import CONFIG_NAME, TEMPLATE, find_config, load_config, parse_config
from cartouche.pipeline import ConvertOptions

from .conftest import SAMPLE


def test_template_gives_defaults():
    assert parse_config(tomllib.loads(TEMPLATE)) == ConvertOptions()


def test_values_are_applied():
    opts = parse_config(
        {
            "split": {"title": "УЧАСТОК «(.+?)»", "end": ""},
            "style": {"scale": 5000, "font": "Arial", "line_width": 0.75},
            "layout": {"scheme_columns": 2},
            "cleanup": {
                "caption_numbers": "drop",
                "replace": [{"find": "a", "with": "b"}],
                "drop": ["^x$"],
            },
            "output": {"targets": ["mapinfo"], "preview": True},
        }
    )
    assert opts.layout.split_by == "УЧАСТОК «(.+?)»"
    assert opts.layout.header_start is None
    assert (opts.scale, opts.font, opts.line_width, opts.preview) == (5000, "Arial", 0.75, True)
    assert opts.layout.scheme_columns == 2
    assert opts.layout.cleanup.caption_numbers == "drop"
    assert opts.layout.cleanup.replace == [("a", "b")]
    assert opts.layout.cleanup.drop == ["^x$"]


@pytest.mark.parametrize(
    "data, message",
    [
        ({"split": {"titel": "x"}}, "split.titel: unknown setting"),
        ({"spilt": {"title": "x"}}, "spilt.title: unknown setting"),
        ({"split": {"title": "(unclosed"}}, "bad regular expression"),
        ({"style": {"scale": "big"}}, "style.scale: expected a number"),
        ({"style": {"scale": 0}}, "must be greater than 0"),
        ({"cleanup": {"caption_numbers": "maybe"}}, "expected one of keep, drop"),
        ({"cleanup": {"replace": [{"with": "x"}]}}, "cleanup.replace[0]"),
        ({"output": {"targets": ["svg"]}}, "output.targets"),
        ({"output": {"preview": "yes"}}, "expected true or false"),
    ],
)
def test_errors_name_the_setting(data, message):
    with pytest.raises(ValueError, match=message.replace("[", r"\[").replace("(", r"\(")):
        parse_config(data)


def test_bad_toml_names_the_file(tmp_path):
    p = tmp_path / CONFIG_NAME
    p.write_text("[split\n", encoding="utf-8")
    with pytest.raises(ValueError, match=CONFIG_NAME):
        load_config(p)


def test_find_config_next_to_input(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "docs" / "a.pdf"
    doc.parent.mkdir()
    assert find_config(doc) is None
    (tmp_path / CONFIG_NAME).write_text("", encoding="utf-8")
    assert find_config(doc) == tmp_path / CONFIG_NAME  # current folder
    (doc.parent / CONFIG_NAME).write_text("", encoding="utf-8")
    assert find_config(doc) == doc.parent / CONFIG_NAME  # next to the input wins


def test_init_writes_template_once(tmp_path, capsys):
    assert main(["init", str(tmp_path)]) == 0
    assert (tmp_path / CONFIG_NAME).read_text(encoding="utf-8") == TEMPLATE
    assert main(["init", str(tmp_path)]) == 1
    assert "already exists" in capsys.readouterr().err
    assert main(["init", str(tmp_path), "--force"]) == 0


def test_convert_uses_config_and_cli_overrides_it(tmp_path, capsys):
    cfg = tmp_path / "project.toml"
    cfg.write_text("[split]\ntitle = 'УЧАСТОК «(.+?)»'\nend = 'РАБОЧИЙ ПРОЕКТ'\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["convert", str(SAMPLE), "-o", str(out), "-c", str(cfg)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["alfa", "beta"]

    out2 = tmp_path / "out2"
    args = ["convert", str(SAMPLE), "-o", str(out2), "-c", str(cfg), "--split-by", ""]
    assert main(args) == 0
    assert [p.name for p in out2.iterdir()] == ["sample"]  # rule switched off from the CLI
    assert "config:" in capsys.readouterr().out


def test_bad_config_is_a_clean_error(tmp_path, capsys):
    cfg = tmp_path / CONFIG_NAME
    cfg.write_text("[style]\nscale = 'x'\n", encoding="utf-8")
    assert main(["convert", str(SAMPLE), "-o", str(tmp_path / "o"), "-c", str(cfg)]) == 1
    assert "style.scale" in capsys.readouterr().err
