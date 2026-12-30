"""
Array operations for native series, Narwhals series and Python sequences

Plotting code can inspect dtype kinds, convert values to NumPy and
sort mixed types without choosing a dataframe backend.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import Any

    from ._backend import Series


def as_series(obj: Any) -> Series | None:
    """
    Recognise a native or wrapped series

    Parameters
    ----------
    obj :
        Object to inspect without constructing a column from its values.

    Returns
    -------
    :
        The original Narwhals series, a wrapper around a native series
        on its own backend, or `None` for other inputs.
    """
    if isinstance(obj, nw.Series):
        return obj
    if isinstance(obj, nw.DataFrame):
        return None
    try:
        return nw.from_native(obj, series_only=True)
    except TypeError:
        return None


def to_numpy(obj: Any) -> np.ndarray:
    """
    Convert a series or array-like input to a NumPy array

    Parameters
    ----------
    obj :
        Native or wrapped series, or other values accepted by
        `np.asarray`.

    Returns
    -------
    :
        The values in input order. Nulls in floating point series
        become NaN. Other inputs follow NumPy's conversion rules.
    """
    s = as_series(obj)
    if s is None:
        return np.asarray(obj)
    if s.dtype.is_float() and s.null_count():
        s = s.fill_null(float("nan"))
    return s.to_numpy()


def _nw_dtype_kind(dtype: Any) -> str:
    if dtype.is_float() or dtype == nw.Decimal:
        return "f"
    elif dtype.is_signed_integer():
        return "i"
    elif dtype.is_unsigned_integer():
        return "u"
    elif dtype == nw.Boolean:
        return "b"
    elif dtype in (nw.Datetime, nw.Date):
        return "M"
    elif dtype == nw.Duration:
        return "m"
    return "O"


def dtype_kind(arr: Any) -> str:
    """
    Identify the NumPy dtype kind of a series or array-like input

    Parameters
    ----------
    arr :
        Values to classify.

    Returns
    -------
    :
        The single-character kind code. Series use `f` for floats and
        decimals, `i` or `u` for integers, `b` for booleans, `M` for
        dates and datetimes, `m` for durations and `O` for other values,
        including strings and categoricals. Other inputs use their
        dtype kind or the kind inferred by NumPy.
    """
    if (s := as_series(arr)) is not None:
        return _nw_dtype_kind(s.dtype)
    if hasattr(arr, "dtype") and hasattr(arr.dtype, "kind"):
        return arr.dtype.kind
    return np.asarray(arr).dtype.kind


def multitype_sort(arr: Iterable[Any]) -> list[Any]:
    """
    Sort values within each type in the order the types first appear

    Parameters
    ----------
    arr :
        Python integers, floats and complex numbers share one group.
        Tuples that cannot be compared, such as regular and polygon
        markers, are ordered by their representation.

    Returns
    -------
    :
        The sorted groups in first-seen order. For example,
        `["b", 1, "a"]` gives `["a", "b", 1]`.

    Raises
    ------
    TypeError
        If values in a non-tuple group cannot be ordered.
    """
    groups = defaultdict(list)
    for x in arr:
        if isinstance(x, (int, float, complex)):
            groups["number"].append(x)
        else:
            groups[type(x)].append(x)

    result = []
    for kind, group in groups.items():
        try:
            result.extend(sorted(group))
        except TypeError:
            if kind is not tuple:
                raise
            result.extend(sorted(group, key=repr))
    return result
