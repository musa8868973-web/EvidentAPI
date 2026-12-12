"""Probe agent configuration (stdlib only, independent from control-plane app)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class AgentConfig:
    """Configuration for an independent EvidentAPI probe agent."""

    api_base_url: str
    agent_token: str
    poll_interval_seconds: float = 5.0
    max_jobs_per_lease: int = 10
    lease_seconds: int = 60
    max_submit_retries: int = 3
    allow_insecure_http: bool = False

    def __post_init__(self) -> None:
        parsed = urlparse(self.api_base_url)
        if parsed.scheme == "http" and not self.allow_insecure_http:
            raise ValueError("AGENT_API_URL must use https:// unless AGENT_ALLOW_INSECURE_HTTP=1.")
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("AGENT_API_URL must be a valid HTTP(S) URL.")
        if not self.agent_token or "." not in self.agent_token:
            raise ValueError("AGENT_TOKEN must be in '<agent_id>.<secret>' format.")

    @classmethod
    def from_env(cls) -> AgentConfig:
        return cls(
            api_base_url=os.environ["AGENT_API_URL"].rstrip("/"),
            agent_token=os.environ["AGENT_TOKEN"],
            poll_interval_seconds=float(os.environ.get("AGENT_POLL_INTERVAL_SECONDS", "5.0")),
            max_jobs_per_lease=int(os.environ.get("AGENT_MAX_JOBS", "10")),
            lease_seconds=int(os.environ.get("AGENT_LEASE_SECONDS", "60")),
            max_submit_retries=int(os.environ.get("AGENT_MAX_RETRIES", "3")),
            allow_insecure_http=os.environ.get("AGENT_ALLOW_INSECURE_HTTP") == "1",
        )
