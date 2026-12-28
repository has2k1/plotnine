"""
Dataframe construction, column assignment and backend conversion

New dataframes take their row count from the supplied columns or an
explicit size. Scalars and length-one columns expand to fit.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from ._series import series

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from narwhals import Implementation

    from ._backend import DataFrame


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, bytes)) or not isinstance(
        value, (Iterable, nw.Series)
    )


def _length(values: Any) -> int | None:
    if _is_scalar(values):
        return None
    return len(values)


def new(
    columns: Mapping[str, Any] | None = None,
    *,
    backend: Implementation,
    n: int | None = None,
) -> DataFrame:
    """
    Build a dataframe from named columns on the requested backend

    Parameters
    ----------
    columns :
        Column names and values in output order. Scalars and length-one
        columns repeat to fill the rows. Omit the mapping to create a
        dataframe with no rows or columns.
    backend :
        Library that will hold the dataframe.
    n :
        Row count for the supplied columns. By default, use the length
        of the longest column, or one row if all values are scalars.

    Returns
    -------
    :
        A Narwhals dataframe on `backend` with the supplied columns.
        An empty mapping gives no rows even when `n` is supplied.

    Raises
    ------
    ValueError
        If a non-scalar column has a length other than one or the
        requested or inferred row count.
    """
    if not columns:
        return nw.from_dict({}, backend=backend)  # pyright: ignore[reportArgumentType]

    if n is None:
        lengths = (_length(value) for value in columns.values())
        n = max((size for size in lengths if size is not None), default=1)

    cols = []
    for name, value in columns.items():
        if _is_scalar(value):
            value = [value] * n
        elif len(value) != n:
            if len(value) == 1:
                value = list(value) * n
            else:
                raise ValueError(
                    f"Column {name!r} has length {len(value)}, expected {n}."
                )
        cols.append(series(value, name, backend=backend))

    # Narwhals cannot build Polars object columns from a dictionary.
    return cols[0].to_frame().with_columns(*cols[1:])


def assign(df: DataFrame, /, **columns: Any) -> DataFrame:
    """
    Add or replace named columns in a dataframe

    Parameters
    ----------
    df :
        Dataframe whose rows receive the new values.
    **columns :
        Column values or Narwhals expressions keyed by name. Scalars
        repeat across the rows. For a dataframe without columns, the
        supplied sequences determine the row count. Scalars alone
        create columns with no rows.

    Returns
    -------
    :
        A dataframe on the original backend. Replacements keep their
        positions and new columns follow in the order supplied. With
        no assignments, the original dataframe passes through.
    """
    if not columns:
        return df

    impl = df.implementation
    if not df.columns:
        has_vectors = any(not _is_scalar(v) for v in columns.values())
        return new(columns, backend=impl, n=None if has_vectors else 0)

    exprs = []
    for name, value in columns.items():
        if isinstance(value, nw.Expr):
            exprs.append(value.alias(name))
        elif (dtype := _literal_dtype(value)) is not None:
            exprs.append(nw.lit(value, dtype).alias(name))
        elif _is_scalar(value):
            exprs.append(series([value] * len(df), name, backend=impl))
        else:
            exprs.append(series(value, name, backend=impl))
    return df.with_columns(*exprs)


def _literal_dtype(value: Any) -> Any:
    """
    Choose a dtype for a Narwhals literal or return `None`
    """
    if isinstance(value, bool):
        return nw.Boolean
    elif isinstance(value, (int, np.integer)):
        return nw.Int64
    elif isinstance(value, (float, np.floating)):
        return nw.Float64
    elif isinstance(value, str):
        return nw.String
    return None


def to_backend(df: DataFrame, backend: Implementation) -> DataFrame:
    """
    Convert a dataframe to another backend

    Parameters
    ----------
    df :
        Dataframe to convert.
    backend :
        Library that will hold the result.

    Returns
    -------
    :
        A Narwhals dataframe on `backend` with the same column names
        and row order. If `df` already uses that backend, the result
        is `df` itself.
    """
    if df.implementation == backend:
        return df
    return new(df.to_dict(as_series=True), backend=backend)
