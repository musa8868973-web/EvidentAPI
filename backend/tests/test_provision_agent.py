"""Tests for operator-only ProbeAgent provisioning CLI."""

from __future__ import annotations

import hashlib
import uuid
from contextlib import contextmanager
from typing import Any

import pytest

from app.models.probe import ProbeAgent
from app.services.agent_service import parse_agent_bearer
from scripts.provision_agent import create_probe_agent, generate_agent_credentials
from scripts.provision_agent import main as provision_main


class _FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []
        self.flushed = False
        self.committed = False

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        self.flushed = True

    def commit(self) -> None:
        self.committed = True


def test_generate_agent_credentials_produces_sha256_hash_and_parseable_token() -> None:
    creds = generate_agent_credentials()
    parsed_id, raw_token = parse_agent_bearer(f"Bearer {creds.plaintext_token}")
    assert parsed_id == creds.agent_id
    assert raw_token == creds.plaintext_token
    assert len(creds.token_hash) == 32
    assert creds.token_hash == hashlib.sha256(creds.plaintext_token.encode("utf-8")).digest()


def test_create_probe_agent_stores_hash_only_and_validates_inputs() -> None:
    session = _FakeSession()
    agent, plaintext = create_probe_agent(session, name="  eu-west-1a ", region=" eu-west ")  # type: ignore[arg-type]
    assert session.flushed is True
    assert len(session.added) == 1
    assert isinstance(agent, ProbeAgent)
    assert agent.name == "eu-west-1a"
    assert agent.region == "eu-west"
    assert agent.active is True
    assert agent.token_hash != plaintext.encode("utf-8")
    assert agent.token_hash == hashlib.sha256(plaintext.encode("utf-8")).digest()

    with pytest.raises(ValueError):
        create_probe_agent(session, name="   ", region="local")  # type: ignore[arg-type]


def test_provision_cli_requires_explicit_confirmation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    called = False

    @contextmanager
    def _should_not_open() -> Any:
        nonlocal called
        called = True
        yield _FakeSession()

    rc = provision_main(
        ["--name", "probe-1", "--region", "local"],
        input_fn=lambda _prompt: "n",
        session_factory=_should_not_open,
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert called is False
    assert "AGENT_TOKEN=" not in out


def test_provision_cli_commits_and_prints_token_once_when_confirmed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_session = _FakeSession()

    @contextmanager
    def _session_ctx() -> Any:
        yield fake_session

    rc = provision_main(
        ["--name", "probe-1", "--region", "local"],
        input_fn=lambda _prompt: "yes",
        session_factory=_session_ctx,
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert fake_session.committed is True
    assert "AGENT_TOKEN=" in out
    token_line = next(line for line in out.splitlines() if line.startswith("AGENT_TOKEN="))
    token = token_line.removeprefix("AGENT_TOKEN=")
    agent_id_str, _ = token.split(".", 1)
    assert uuid.UUID(agent_id_str) == fake_session.added[0].id
