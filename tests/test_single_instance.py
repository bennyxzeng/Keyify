import os

import pytest

import single_instance


@pytest.mark.parametrize("handle, error, first", [
    (1, 0, True),
    (1, single_instance.ERROR_ALREADY_EXISTS, False),
    (None, single_instance.ERROR_ACCESS_DENIED, False),
    (None, 8, True),  # An unrelated failure must not stop Keyify from starting.
])
def test_only_an_existing_copy_blocks_startup(monkeypatch, handle, error, first):
    monkeypatch.setattr(single_instance, "_create_mutex", lambda: (handle, error))
    assert single_instance.is_first_copy() is first


@pytest.mark.skipif(os.name != "nt", reason="uses a real Windows mutex")
def test_real_mutex_detects_a_second_claim(monkeypatch):
    monkeypatch.setattr(single_instance, "MUTEX_NAME", f"Local\\Keyify-Test-{os.getpid()}")
    assert single_instance.is_first_copy() is True
    first_claim = single_instance._mutex
    assert single_instance.is_first_copy() is False
    assert first_claim
