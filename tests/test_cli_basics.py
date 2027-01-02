"""Welcome screen, demo, colour and error messages of the command line entry point."""

from __future__ import annotations

import argparse
import json
import re
import runpy
import shlex
import sys
from pathlib import Path

import pytest

from brillq_digest._console import explain, run_cli
from brillq_digest.cli import main

PROG = "brillq-digest"
DEBUG = "BRILLQ_DEBUG"
PHRASES = ['times smaller']
ESCAPE = "\x1b["


def _plain(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


@pytest.fixture(autouse=True)
def plain_environment(monkeypatch):
    for name in ("FORCE_COLOR", "CLICOLOR_FORCE", "NO_COLOR", DEBUG):
        monkeypatch.delenv(name, raising=False)


def test_welcome_screen_points_to_the_demo(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert f"{PROG} demo" in out and f"{PROG} --help" in out and ESCAPE not in out


def test_help_explains_every_command_and_option(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "200")

    def told(*command):
        with pytest.raises(SystemExit) as stop:
            main([*command, "--help"])
        assert stop.value.code == 0
        return capsys.readouterr().out

    commands = re.search(r"\{([a-z,-]+)\}", told())[1].split(",")
    assert "demo" in commands
    for command in ([], *([name] for name in commands)):
        # a line of its own that no explanation follows, neither behind it nor below it
        assert re.findall(rf"(?m)^ {{2,4}}(?!\{{|{PROG} )(\S+(?: \S+)*)$(?!\n {{10,}}\S)", told(*command)) == [], command


class Understood(BaseException):
    """The program has read its arguments and found nothing wrong with them."""


def test_every_command_in_the_documents_is_understood(capsys, monkeypatch):
    understand = argparse.ArgumentParser.parse_args

    def only_read(self, arguments=None, namespace=None):
        understand(self, arguments, namespace)
        raise Understood

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", only_read)
    root, seen = Path(__file__).resolve().parent.parent, 0
    for document in (root / "README.md", *root.glob("skills/*/SKILL.md")):
        text = re.sub(r"\\\n\s*", " ", document.read_text(encoding="utf-8"))
        lines = "\n".join(re.findall(r"(?ms)^ *```\w*\n(.*?)^ *```", text) + re.findall(rf"`({PROG} [^`\n]+)`", text))
        for line in re.findall(rf"(?m)^(?! *pip )(?:|.*?[\s(]){PROG} (.+)$", re.sub(r"<[^<>\n]+>", "1", lines)):
            words = shlex.split(re.split(r"\s#\s|[|>)]", line)[0])
            try:
                main(words)
            except Understood:
                seen += 1
            except SystemExit as stop:  # the name of a command alone, as in a sentence about it, misses its arguments
                assert not stop.code or (len(words) == 1 and "the following arguments are required" in capsys.readouterr().err), (document.name, line)
    assert seen >= 5


def test_demo_runs_on_built_in_data(capsys):
    assert main(["demo"]) == 0
    captured = capsys.readouterr()
    for phrase in PHRASES:
        assert phrase in captured.out
    assert ESCAPE not in captured.out
    assert "Traceback (most recent call last)" not in captured.out + captured.err


def test_colour_only_when_asked_for(capsys, monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert main([]) == 0
    assert ESCAPE in capsys.readouterr().out
    assert main(["demo"]) == 0
    coloured = capsys.readouterr().out
    assert ESCAPE in coloured
    for phrase in PHRASES:
        assert phrase in _plain(coloured)
    monkeypatch.setenv("NO_COLOR", "1")
    assert main([]) == 0
    assert ESCAPE not in capsys.readouterr().out


def test_python_dash_m_runs_the_same_tool(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", [PROG, "--version"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("brillq_digest", run_name="__main__")
    assert stop.value.code == 0
    assert capsys.readouterr().out.startswith(PROG)


def test_output_that_cannot_show_a_character_does_not_fail(monkeypatch):
    import io

    stream = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    monkeypatch.setattr(sys, "stdout", stream)
    assert run_cli(lambda args: print("café “quoted”") or 0, PROG, ["x"]) == 0
    stream.flush()
    assert stream.buffer.getvalue().decode("ascii").strip() == "caf? ?quoted?"


def test_wrong_input_gives_a_message_not_a_traceback(capsys, monkeypatch):
    def missing(args):
        raise FileNotFoundError(2, "No such file or directory", "missing.json")

    def odd(args):
        raise KeyError("results")

    assert run_cli(missing, PROG, ["x"]) == 2
    error = capsys.readouterr().err
    assert error.startswith(f"{PROG}: no such file or folder: missing.json") and "Traceback" not in error
    assert run_cli(odd, PROG, ["x"]) == 2
    assert f"set {DEBUG}=1" in capsys.readouterr().err
    assert "not valid JSON" in explain(json.JSONDecodeError("Expecting value", "", 0))
    assert "UTF-8" in explain(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"))
    monkeypatch.setenv(DEBUG, "1")
    with pytest.raises(KeyError):
        run_cli(odd, PROG, ["x"])


def test_a_missing_file_and_a_folder_in_its_place_are_named_in_one_line(tmp_path, capsys):
    for path, words in ((str(tmp_path / "none"), "no such file or folder: "), (str(tmp_path), "is a folder, a file is expected")):
        assert main(["table", path]) == 2
        out, error = capsys.readouterr()
        assert out == "" and error.startswith(f"{PROG}: ") and words in error and error.count("\n") == 1


def test_a_column_with_dates_is_named_when_no_time_is_given(tmp_path, capsys):
    """Without the times a digest can only number the points, and the file often has them."""
    def run(text, *more):
        (tmp_path / "meter.csv").write_text(text, encoding="utf-8")
        code = main(["series", str(tmp_path / "meter.csv"), *more])
        said = capsys.readouterr()
        return code, said.out, said.err

    meter = "Data i godzina;Zu\u017cycie [kWh]\n" + "".join(f"{d:02d}.01.2026 12:00;{d},5\n" for d in range(1, 31))
    hint = 'brillq-digest: "Data i godzina" holds dates; add --time "Data i godzina" and the digest says when things happened\n'
    code, out, err = run(meter)
    assert code == 0 and "at #0" in out and err == hint
    assert run(meter, "--value", "Zu\u017cycie [kWh]")[2] == hint and run(meter, "--json")[2].endswith(hint)
    code, out, err = run(meter, "--time", "Data i godzina")
    assert code == 0 and "2026-01-01 12:00 to 2026-01-30 12:00, every day" in out and err == ""
    assert run("place,kWh\n" + "Berlin,4\nWarsaw,5\n" * 9)[2] == ""
    assert run("when,kWh\n" + "20260105,4\n20260106,5\n" * 9)[2].startswith('brillq-digest: "when" holds dates')
