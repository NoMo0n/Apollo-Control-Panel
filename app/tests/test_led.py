import pytest

from led import MAX_PATTERN, MODES, clean_pattern, mode_value


def test_mode_values_match_firmware():
    assert MODES == {"off": 0, "on": 1, "blink": 2, "fast": 3, "pattern": 4}
    assert mode_value("fast") == 3
    assert mode_value(200) == 200
    with pytest.raises(ValueError):
        mode_value(300)


def test_clean_pattern_is_even_and_clamped():
    assert clean_pattern([100, 200]) == [100, 200]
    assert clean_pattern([100]) == [100, 500]                 # odd: closing gap added
    assert clean_pattern([1, 99999]) == [10, 65535]           # clamped to the firmware's range
    long = clean_pattern([100] * 40)
    assert len(long) == MAX_PATTERN and len(long) % 2 == 0
