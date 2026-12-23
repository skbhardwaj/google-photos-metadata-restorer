import argparse

import pytest

from takeout_metadata_restorer.main import _positive_int


class TestPositiveInt:
    def test_accepts_positive_integer(self):
        assert _positive_int("4") == 4

    @pytest.mark.parametrize("value", ["0", "-2"])
    def test_rejects_non_positive_integer(self, value):
        with pytest.raises(argparse.ArgumentTypeError):
            _positive_int(value)

    def test_rejects_non_integer(self):
        with pytest.raises(argparse.ArgumentTypeError):
            _positive_int("many")
