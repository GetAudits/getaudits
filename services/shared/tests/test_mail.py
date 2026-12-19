"""Sending email (006 T11; plan A19): the file transport for local runs and SES in AWS."""

import json

import pytest
from getaudits_shared.mail import Email, FileTransport, SesTransport, transport_from_env


def test_file_transport_appends_one_json_line_per_email(tmp_path):
    path = tmp_path / "mail" / "mail.jsonl"
    transport = FileTransport(path)
    transport.send(Email(to="sam@example.com", subject="Hello", text="Body", tags={"kind": "x"}))
    transport.send(Email(to="kim@example.com", subject="Again", text="More"))
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [m["to"] for m in lines] == ["sam@example.com", "kim@example.com"]
    assert lines[0]["subject"] == "Hello"
    assert lines[0]["tags"] == {"kind": "x"}


class FakeSes:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def send_email(self, **kwargs):
        self.calls.append(kwargs)
        return {"MessageId": "m-1"}


def test_ses_transport_sends_from_the_sender_with_the_configuration_set():
    client = FakeSes()
    transport = SesTransport("noreply@example.com", "getaudits-dev", client=client)
    message_id = transport.send(
        Email(
            to="sam@example.com",
            subject="Hi",
            text="Plain",
            html="<p>Plain</p>",
            tags={"kind": "code"},
        )
    )
    assert message_id == "m-1"
    [call] = client.calls
    assert call["Source"] == "noreply@example.com"
    assert call["Destination"] == {"ToAddresses": ["sam@example.com"]}
    assert call["ConfigurationSetName"] == "getaudits-dev"
    assert call["Message"]["Body"]["Text"]["Data"] == "Plain"
    assert call["Message"]["Body"]["Html"]["Data"] == "<p>Plain</p>"
    assert call["Tags"] == [{"Name": "kind", "Value": "code"}]


def test_transport_from_env(monkeypatch, tmp_path):
    monkeypatch.delenv("GETAUDITS_MAIL_FILE", raising=False)
    monkeypatch.delenv("GETAUDITS_SES_SENDER", raising=False)
    assert transport_from_env() is None
    monkeypatch.setenv("GETAUDITS_MAIL_FILE", str(tmp_path / "m.jsonl"))
    assert isinstance(transport_from_env(), FileTransport)


@pytest.mark.parametrize("bad", ["", "no-at-sign", "a@b\nBcc: x@y"])
def test_one_plain_address_only(bad):
    with pytest.raises(ValueError):
        Email(to=bad, subject="s", text="t")
