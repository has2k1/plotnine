"""
Missing value checks, finiteness masks and key normalisation

Masks mark missing values without changing the input. Normalising
keys lets NaNs and nulls compare equal during grouping and deduplication.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from ._arrays import as_series
from ._series import series

if TYPE_CHECKING:
    from typing import Any

    from ._backend import DataFrame, Series


def is_missing(s: Series) -> Series:
    """
    Mark missing values in a series

    Parameters
    ----------
    s :
        Column to check for nulls and floating point NaNs.

    Returns
    -------
    :
        A mask on the same backend in row order. Nulls and NaNs give
        `True`. In object columns, the missing values are `None` and
        Python floating point NaNs.
    """
    if s.dtype.is_float():
        return s.is_null() | s.is_nan().fill_null(value=True)
    elif s.dtype == nw.Object:
        values = [
            v is None or (isinstance(v, float) and np.isnan(v)) for v in s
        ]
        return series(values, s.name, backend=s.implementation)
    return s.is_null()


def is_finite(s: Series) -> Series:
    """
    Mark values that are present and finite

    Parameters
    ----------
    s :
        Column to check.

    Returns
    -------
    :
        A mask on the same backend in row order. Missing values and
        numeric infinities give `False`. Every present value in a
        non-numeric column gives `True`.
    """
    if s.dtype.is_numeric():
        return s.is_finite().fill_null(value=False)
    return ~is_missing(s)


def numpy_missing_mask(values: Any) -> np.ndarray:
    """
    Mark missing values in a NumPy mask

    Parameters
    ----------
    values :
        Native or wrapped series, NumPy array or sequence. A tuple
        in a sequence counts as one item.

    Returns
    -------
    :
        A boolean array in input order. Series use the same rules as
        `is_missing`. For arrays and sequences, missing values include
        `None`, NaN, NaT and pandas NA. A two-dimensional object array
        gives one entry per row, true only if every item is missing.
    """
    if (s := as_series(values)) is not None:
        return is_missing(s).to_numpy()

    if isinstance(values, np.ndarray):
        arr = values
    else:
        # Keep tuples intact and avoid turning NaNs into strings.
        arr = np.empty(len(values), dtype=object)
        arr[:] = list(values)
    kind = arr.dtype.kind
    if kind in "fc":
        return np.isnan(arr)
    elif kind in "Mm":
        return np.isnat(arr)
    elif kind == "O":
        if arr.ndim > 1:
            # NumPy may have expanded each tuple into a row.
            return np.array(
                [all(is_missing_scalar(v) for v in row) for row in arr],
                dtype=bool,
            )
        return np.array(
            [is_missing_scalar(v) for v in arr.ravel()], dtype=bool
        )
    return np.zeros(arr.shape, dtype=bool)


def is_missing_scalar(v: Any) -> bool:
    """
    Recognise a missing scalar without testing its truth value

    Parameters
    ----------
    v :
        Individual value to check.

    Returns
    -------
    :
        `True` for `None`, floating point NaN, NumPy datetime or
        timedelta NaT, and pandas NA or NaT. Other values give `False`.
    """
    if v is None:
        return True
    if isinstance(v, (float, np.floating)):
        return bool(np.isnan(v))
    if isinstance(v, (np.datetime64, np.timedelta64)):
        return bool(np.isnat(v))
    # pandas NA & NaT
    return type(v).__name__ in ("NAType", "NaTType")


def normalise_keys(df: DataFrame) -> DataFrame:
    """
    Give missing keys a common representation before comparing rows

    Parameters
    ----------
    df :
        Dataframe of keys to group or deduplicate.

    Returns
    -------
    :
        A dataframe on the original backend in row order. Floating
        point NaNs become nulls and missing pandas object values become
        `None`, so they share a key with other nulls in the column.
    """
    replacements = []
    for name, dtype in df.schema.items():
        if dtype.is_float():
            replacements.append(nw.col(name).fill_nan(None))
        elif df.implementation.is_pandas_like():
            # Narwhals can report a pandas object column as String.
            s = df[name].to_native()
            if s.dtype == object:
                values = s.where(s.notna(), None)
                replacements.append(nw.from_native(values, series_only=True))
    return df.with_columns(*replacements) if replacements else df
