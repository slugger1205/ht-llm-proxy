import hashlib
import json

from llm_gateway import tokens
from llm_gateway.__main__ import main


def test_check_accepts_the_example_config(capsys):
    assert main(["--config", "config.example.json", "--check"]) == 0
    assert "2 profile(s)" in capsys.readouterr().out


def test_token_tool_writes_only_the_hash(tmp_path, capsys):
    path = tmp_path / "config.json"
    path.write_text(open("config.example.json").read())
    assert tokens.main(["wecook", "--write", str(path)]) == 0
    token = capsys.readouterr().out.strip()
    data = json.loads(path.read_text())
    assert data["profiles"]["wecook"]["token_sha256"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in path.read_text()


def test_token_tool_refuses_an_unknown_profile(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(open("config.example.json").read())
    assert tokens.main(["nobody", "--write", str(path)]) == 2
