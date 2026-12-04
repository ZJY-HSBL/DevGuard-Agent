"""A deliberately buggy calculator module used for Agent demonstrations.

Contains real, reproducible defects:
1. divide() does not handle division by zero (should raise ValueError).
2. average() has an off-by-one / empty-input bug.
"""


def add(a, b):
    """Return the sum of two numbers."""
    return a + b


def divide(a, b):
    """Divide a by b.

    BUG: does not validate b == 0, so it raises ZeroDivisionError instead of
    the documented ValueError.
    """
    return a / b


def average(values):
    """Return the arithmetic mean of values.

    BUG: does not handle the empty-input case (should return 0.0).
    """
    return sum(values) / len(values)
