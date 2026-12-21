"""The human-approval gate: one-time, per-signer tokens bound to the previewed placement."""

from __future__ import annotations

import dataclasses
import secrets

import pytest

from penyaku.gateway.mcp.gate import (
    CONFIRMATION_MISMATCH,
    CONFIRMATION_REQUIRED,
    CONFIRMATION_TOKEN_INVALID,
    ConfirmationGate,
    GateError,
    PlacementBinding,
    token_ttl_seconds_from_environment,
)

A4_PLACEMENT = PlacementBinding(
    signer="Alice",
    source_sha256="a" * 64,
    image_sha256="b" * 64,
    page=1,
    x=100.0,
    y=200.0,
    width=150.0,
    height=50.0,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_gate(ttl: float = 900.0) -> tuple[ConfirmationGate, FakeClock]:
    clock = FakeClock()
    return ConfirmationGate(ttl_seconds=ttl, clock=clock, mint_token=lambda _: "token-1"), clock


def test_a_fresh_token_validates_for_the_same_binding() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    gate.validate_and_consume(confirmation["confirmToken"], A4_PLACEMENT)


def test_the_token_is_one_time() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    gate.validate_and_consume(confirmation["confirmToken"], A4_PLACEMENT)
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(confirmation["confirmToken"], A4_PLACEMENT)
    assert raised.value.code == CONFIRMATION_TOKEN_INVALID


def test_signing_without_a_token_is_refused_with_the_preview_hint() -> None:
    gate, _ = make_gate()
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(None, A4_PLACEMENT)
    assert raised.value.code == CONFIRMATION_REQUIRED
    assert "preview" in raised.value.hint
    # the hint names the sign parameter the agent must fill, snake_case as in the schema
    assert "confirm_token" in raised.value.hint


def test_an_unknown_token_is_refused() -> None:
    gate, _ = make_gate()
    gate.issue(A4_PLACEMENT)
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume("no-such-token", A4_PLACEMENT)
    assert raised.value.code == CONFIRMATION_TOKEN_INVALID


def test_an_expired_token_is_refused() -> None:
    gate, clock = make_gate(ttl=60.0)
    confirmation = gate.issue(A4_PLACEMENT)
    clock.now += 61.0
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(confirmation["confirmToken"], A4_PLACEMENT)
    assert raised.value.code == CONFIRMATION_TOKEN_INVALID


def test_a_token_from_a_different_signer_does_not_sign() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    other_signer = dataclasses.replace(A4_PLACEMENT, signer="Bob")
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(confirmation["confirmToken"], other_signer)
    assert raised.value.code == CONFIRMATION_MISMATCH


def test_a_moved_document_with_changed_content_does_not_sign() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    changed_document = dataclasses.replace(A4_PLACEMENT, source_sha256="c" * 64)
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(confirmation["confirmToken"], changed_document)
    assert raised.value.code == CONFIRMATION_MISMATCH


def test_a_shifted_placement_does_not_sign() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    shifted = dataclasses.replace(A4_PLACEMENT, y=200.5)
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(confirmation["confirmToken"], shifted)
    assert raised.value.code == CONFIRMATION_MISMATCH


def test_a_mismatch_does_not_burn_the_token() -> None:
    gate, _ = make_gate()
    confirmation = gate.issue(A4_PLACEMENT)
    shifted = dataclasses.replace(A4_PLACEMENT, y=200.5)
    with pytest.raises(GateError):
        gate.validate_and_consume(confirmation["confirmToken"], shifted)
    gate.validate_and_consume(confirmation["confirmToken"], A4_PLACEMENT)


def test_pending_tokens_are_bounded() -> None:
    clock = FakeClock()
    gate = ConfirmationGate(ttl_seconds=900.0, max_pending=2, clock=clock, mint_token=secrets.token_urlsafe)
    oldest = gate.issue(A4_PLACEMENT)["confirmToken"]
    gate.issue(A4_PLACEMENT)
    newest = gate.issue(A4_PLACEMENT)["confirmToken"]
    with pytest.raises(GateError) as raised:
        gate.validate_and_consume(oldest, A4_PLACEMENT)
    assert raised.value.code == CONFIRMATION_TOKEN_INVALID
    gate.validate_and_consume(newest, A4_PLACEMENT)


def test_the_confirmation_fragment_carries_the_ttl_and_the_binding() -> None:
    gate, _ = make_gate(ttl=120.0)
    confirmation = gate.issue(A4_PLACEMENT)
    assert confirmation["expiresInSeconds"] == 120
    assert confirmation["binding"] == A4_PLACEMENT.as_json()
    assert confirmation["confirmToken"]


def test_ttl_comes_from_the_environment() -> None:
    assert token_ttl_seconds_from_environment({}) == 900.0
    assert token_ttl_seconds_from_environment({"PENYAKU_MCP_TOKEN_TTL_SECONDS": "30"}) == 30.0
    assert token_ttl_seconds_from_environment({"PENYAKU_MCP_TOKEN_TTL_SECONDS": "nonsense"}) == 900.0
    assert token_ttl_seconds_from_environment({"PENYAKU_MCP_TOKEN_TTL_SECONDS": "0"}) == 900.0
    assert token_ttl_seconds_from_environment({"PENYAKU_MCP_TOKEN_TTL_SECONDS": "-5"}) == 900.0
