"""Unit tests for the triage script. No network and no Perforce server needed."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "shared-library/resources/buildmedic"))
import triage  # noqa: E402

GOOD = {
    "category": "test_failure",
    "root_cause": "Critical hits are tripled.",
    "suspect_file": "src/BuildFarm.App/DamageCalculator.cs",
    "suspect_changelist": "@42",
    "suggested_fix": "Multiply by 2.",
    "confidence": "high",
}


def response(text, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason, model="test-model",
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
    )


class FakeClient:
    def __init__(self, result):
        self.result, self.requests = result, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(request)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def console(tmp_path, monkeypatch):
    monkeypatch.delenv("TRIAGE_CHANGE", raising=False)
    monkeypatch.delenv("TRIAGE_MODEL", raising=False)
    path = tmp_path / "console.log"
    path.write_text("error CS1002: ; expected")
    return path


def test_parse_normalises_changelist():
    assert triage.parse_response(response(json.dumps(GOOD)))["suspect_changelist"] == "42"


@pytest.mark.parametrize("bad", [
    response("not json"),
    response("[]"),
    response(json.dumps({**GOOD, "confidence": "certain"})),
    response(json.dumps({"category": "unknown"})),
    response(json.dumps(GOOD), stop_reason="refusal"),
    response(json.dumps(GOOD), stop_reason="max_tokens"),
])
def test_parse_rejects_bad_responses(bad):
    with pytest.raises(ValueError):
        triage.parse_response(bad)


def test_successful_triage_writes_all_outputs(console, tmp_path):
    client = FakeClient(response(json.dumps(GOOD)))
    result = triage.triage(console, tmp_path / "none", client=client)
    triage.write_outputs(tmp_path, result)

    assert result["status"] == "ok"
    assert "Critical hits" in (tmp_path / "triage.md").read_text()
    assert "high confidence" in (tmp_path / "description.txt").read_text()
    request = client.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["fallbacks"] == "default"
    assert "CS1002" in request["messages"][0]["content"]
    assert "tools" not in request  # the model must not be able to act


def test_api_error_degrades_gracefully(console, tmp_path):
    result = triage.triage(console, tmp_path, client=FakeClient(ConnectionError("unreachable")))
    assert result["status"] == "unavailable"
    assert "unreachable" in result["reason"]


def test_missing_key_exits_zero(console, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code = triage.main(["--console", str(console), "--results", str(tmp_path), "--out", str(tmp_path)])
    assert code == 0
    assert json.loads((tmp_path / "triage.json").read_text())["status"] == "unavailable"


def test_secrets_are_redacted():
    text = triage.redact("key sk-ant-abc_123 password=hunter2 ticket " + "A1" * 16)
    assert "sk-ant" not in text and "hunter2" not in text and "A1A1" not in text


def test_failed_tests_are_summarised(tmp_path):
    (tmp_path / "r.xml").write_text(
        '<testsuites><testsuite><testcase classname="T" name="ok"/>'
        '<testcase classname="T" name="bad"><failure message="Expected: 60">at X.cs:line 3</failure>'
        "</testcase></testsuite></testsuites>"
    )
    summary = triage.failed_tests(tmp_path)
    assert "1 failed of 2" in summary and "Expected: 60" in summary and "line 3" in summary


def test_truncation_keeps_the_end_of_the_log():
    assert triage.tail("a" * 10 + "END", 5).endswith("aaEND")


def test_console_tail_drops_noise_and_keeps_errors():
    log = "\n".join(["error CS1002: ; expected", "[Pipeline] sh", "[2026-12-05T06:00:00.1Z] (p4):cmd:... p4 login",
                     "[2026-12-05T06:00:00.2Z] p4 login -s", "", "Finished"])
    assert triage.console_tail(log) == "error CS1002: ; expected\nFinished"
