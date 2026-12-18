"""Operator-only CLI to provision a ProbeAgent in PostgreSQL.

Usage (from backend/):
    python -m scripts.provision_agent --name "eu-west-1a" --region "eu-west"
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.sync_session import sync_session
from app.models.probe import ProbeAgent


@dataclass(frozen=True)
class ProvisionedAgentCredentials:
    """Generated ProbeAgent identity and one-time plaintext token."""

    agent_id: uuid.UUID
    plaintext_token: str
    token_hash: bytes


def generate_agent_credentials() -> ProvisionedAgentCredentials:
    """Generate a UUID and 256-bit random token, returning only its SHA-256 hash for storage."""
    agent_id = uuid.uuid4()
    secret = secrets.token_urlsafe(32)
    plaintext_token = f"{agent_id}.{secret}"
    token_hash = hashlib.sha256(plaintext_token.encode("utf-8")).digest()
    return ProvisionedAgentCredentials(
        agent_id=agent_id,
        plaintext_token=plaintext_token,
        token_hash=token_hash,
    )


def create_probe_agent(
    session: Session,
    *,
    name: str,
    region: str,
) -> tuple[ProbeAgent, str]:
    """Create and flush a ProbeAgent row; returns (agent, one_time_plaintext_token)."""
    clean_name = name.strip()
    clean_region = region.strip()
    if not clean_name:
        raise ValueError("Agent name must not be empty.")
    if not clean_region:
        raise ValueError("Agent region must not be empty.")

    creds = generate_agent_credentials()
    agent = ProbeAgent(
        id=creds.agent_id,
        name=clean_name,
        region=clean_region,
        token_hash=creds.token_hash,
        active=True,
    )
    session.add(agent)
    session.flush()
    return agent, creds.plaintext_token


def main(
    argv: list[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    session_factory: Callable[[], object] = sync_session,
) -> int:
    """Parse CLI args, require explicit confirmation, and print token once."""
    parser = argparse.ArgumentParser(
        description="Provision a new EvidentAPI ProbeAgent (stores SHA-256 hash only)."
    )
    parser.add_argument("--name", required=True, help="Human-readable agent name")
    parser.add_argument("--region", required=True, help="Probe region identifier (e.g. local)")
    args = parser.parse_args(argv)

    clean_name = args.name.strip()
    clean_region = args.region.strip()
    if not clean_name or not clean_region:
        print("Error: --name and --region must be non-empty.", file=sys.stderr)
        return 1

    confirmation = input_fn(
        f"Confirm creation of ProbeAgent '{clean_name}' in region '{clean_region}'? [y/N]: "
    )
    if confirmation.strip().lower() not in {"y", "yes"}:
        print("Aborted. No ProbeAgent was created.")
        return 1

    with session_factory() as session:  # type: ignore[attr-defined]
        agent, plaintext_token = create_probe_agent(
            session,
            name=clean_name,
            region=clean_region,
        )
        session.commit()

    print(f"Created ProbeAgent: id={agent.id} name={agent.name} region={agent.region}")
    print("IMPORTANT: Copy AGENT_TOKEN now. It will NOT be displayed again:")
    print(f"AGENT_TOKEN={plaintext_token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
