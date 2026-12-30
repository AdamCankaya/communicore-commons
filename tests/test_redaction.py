import pytest

from communicore.redaction import redact


@pytest.mark.parametrize("sample,secret", [
    ("AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
    ("ASIAIOSFODNN7EXAMPLE", "ASIAIOSFODNN7EXAMPLE"),
    ("token xoxb-1234567890-abcdefghijkl", "xoxb-1234567890-abcdefghijkl"),
    ("key AIzaSyA12345678901234567890123456789012", "AIzaSyA12345678901234567890123456789012"),
    ("hf_1234567890abcdefghij", "hf_1234567890abcdefghij"),
    ("npm_1234567890abcdefghij", "npm_1234567890abcdefghij"),
    ("https://alice:s3cr3tpass@example.com/repo.git", "s3cr3tpass"),
    ("sk-1234567890abcdef", "sk-1234567890abcdef"),
    ("Authorization: Bearer abcdef1234567890", "abcdef1234567890"),
])
def test_redacts_common_credentials(sample, secret):
    cleaned = redact(sample)
    assert secret not in cleaned
    assert "[REDACTED]" in cleaned


def test_url_userinfo_preserves_scheme_and_host():
    cleaned = redact("Cloning https://alice:supersecret@github.com/org/repo.git")
    assert cleaned == "Cloning https://[REDACTED]@github.com/org/repo.git"


def test_precompiled_env_and_path_redaction():
    assert redact("MY_VAR=secret_value", redact_env=True) == "[REDACTED_ENV]"
    assert redact("MY_VAR=visible_value", redact_env=False) == "MY_VAR=visible_value"
    assert redact(r"C:\Users\alice\repo", redact_paths=True) == r"[USER]\repo"
    assert redact("/home/alice/repo", redact_paths=True) == "[USER]/repo"
    assert redact("/home/alice/repo", redact_paths=False) == "/home/alice/repo"


def test_benign_text_is_preserved():
    text = "Running pytest on communicore/telemetry/engine.py"
    assert redact(text) == text
