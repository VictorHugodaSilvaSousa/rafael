from main import (
    _flatten_exception_text,
    _is_invalid_live_payload_error,
    _is_terminal_live_error,
)


def test_nested_1007_is_classified_as_invalid_payload():
    error = ExceptionGroup(
        "unhandled errors in a TaskGroup",
        [ValueError("received 1007 (invalid frame payload data) Request contains an invalid argument.")],
    )
    assert "1007" in _flatten_exception_text(error)
    assert _is_invalid_live_payload_error(error) is True


def test_nested_1008_is_classified_as_terminal_live_error():
    error = ExceptionGroup(
        "unhandled errors in a TaskGroup",
        [ValueError("received 1008 (policy violation) Live access denied")],
    )
    assert _is_terminal_live_error(error) is True


def test_unrelated_exception_is_not_classified_as_live_policy_or_payload():
    error = ExceptionGroup(
        "unhandled errors in a TaskGroup",
        [TimeoutError("temporary network timeout")],
    )
    assert _is_invalid_live_payload_error(error) is False
    assert _is_terminal_live_error(error) is False
