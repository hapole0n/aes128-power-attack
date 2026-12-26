"""The commands from the README."""

import pytest

from aesleak.cli import main


def test_generate_and_attack(tmp_path, capsys):
    file = str(tmp_path / "traces.npz")
    assert main(["generate", "--core", "plain", "-n", "1500", "--sigma", "2", "-o", file]) == 0
    assert main(["attack", file]) == 0
    out = capsys.readouterr().out
    assert "ciphertexts correct" in out
    assert "found  0f1571c947d9e8590cb7add6af7f6798" in out


def test_attack_on_the_dom_core_fails(tmp_path, capsys):
    file = str(tmp_path / "traces.npz")
    assert main(["generate", "--core", "dom", "-n", "4096", "--model", "registers", "-o", file]) == 0
    assert main(["attack", file]) == 1
    assert "bytes of the last round key are wrong" in capsys.readouterr().out


def test_tvla(capsys):
    assert main(["tvla", "--core", "plain", "-n", "4096"]) == 0
    assert capsys.readouterr().out.count("LEAKS") == 3


def test_missing_file(capsys):
    assert main(["attack", "nothing.npz"]) == 2
    assert "nothing.npz" in capsys.readouterr().err


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert capsys.readouterr().out.strip() == "1.0.0"
