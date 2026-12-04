"""Baseline tests for the calculator. These pass on the buggy code."""

from calculator import add, divide, average


def test_add():
    assert add(2, 3) == 5


def test_divide_normal():
    assert divide(10, 2) == 5.0


def test_average_normal():
    assert average([1, 2, 3]) == 2.0
