import pytest
from getaudits_shared.ids import is_id, new_id, normalize_id


def test_new_id_is_32_lowercase_hex():
    value = new_id()
    assert len(value) == 32
    assert value == value.lower()
    assert is_id(value)


def test_new_ids_are_unique():
    assert len({new_id() for _ in range(100)}) == 100


@pytest.mark.parametrize("bad", ["", "abc", "g" * 32, "A" * 32, "a" * 31, "a" * 33, None, 5])
def test_is_id_rejects(bad):
    assert not is_id(bad)


def test_normalize_accepts_dashed_uuid_and_uppercase():
    assert (
        normalize_id("123E4567-E89B-12D3-A456-426614174000") == "123e4567e89b12d3a456426614174000"
    )
    assert normalize_id("123e4567e89b12d3a456426614174000") == "123e4567e89b12d3a456426614174000"


@pytest.mark.parametrize("bad", ["", "nope", "1' OR '1'='1", "123e4567e89b12d3a45642661417400"])
def test_normalize_rejects(bad):
    with pytest.raises(ValueError, match="valid id"):
        normalize_id(bad)
