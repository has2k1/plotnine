"""
Row selection, stable sorting and deduplication

Positional selection preserves the requested order and repeated
positions. Deduplication keeps the first row for each distinct key.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from ._series import series

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from ._backend import DataFrame


def filter_rows(df: DataFrame, mask: Any) -> DataFrame:
    """
    Keep rows selected by a boolean mask

    Parameters
    ----------
    df :
        Dataframe to filter.
    mask :
        One flag per row, supplied as a Narwhals series on the same
        backend, a NumPy array or a sequence.

    Returns
    -------
    :
        The rows with true flags in their original order, on the same
        backend as `df`.
    """
    if not isinstance(mask, nw.Series):
        mask = series(
            np.asarray(mask, dtype=bool), "mask", backend=df.implementation
        )
    return df.filter(mask)


def take(df: DataFrame, indices: Any) -> DataFrame:
    """
    Select rows by position

    Parameters
    ----------
    df :
        Dataframe to select from.
    indices :
        Zero-based row positions in the desired order.

    Returns
    -------
    :
        A dataframe on the original backend with one row per position,
        including repeats. An empty selection keeps the schema.
    """
    indices = np.asarray(indices, dtype=np.int64)
    if not len(indices):
        return df.head(0)
    return df[indices.tolist()]


def sort(
    df: DataFrame,
    by: str | Sequence[str],
    descending: bool | Sequence[bool] = False,
    nulls_last: bool = True,
) -> DataFrame:
    """
    Sort rows stably by one or more columns

    Parameters
    ----------
    df :
        Dataframe to sort.
    by :
        Column names in order of precedence, or a single column name.
    descending :
        Whether to reverse the order for all keys, or one flag per key.
        By default, each key sorts in ascending order.
    nulls_last :
        Whether to place nulls last, as by default, or first when
        `False`.

    Returns
    -------
    :
        A dataframe on the original backend. Rows with equal keys keep
        their input order. Outside pandas, categorical columns other
        than enums sort by their string labels.
    """
    by = [by] if isinstance(by, str) else list(by)
    if isinstance(descending, bool):
        descending = [descending] * len(by)
    order = "__plotnine_row_order__"

    # Some backends sort categories by first appearance. Sorting the
    # labels gives lexical order regardless of the storage order.
    keys, temp = [], []
    for i, col in enumerate(by):
        if (
            df.schema[col] == nw.Categorical
            and not df.implementation.is_pandas_like()
        ):
            key = f"__plotnine_sort_key_{i}__"
            df = df.with_columns(nw.col(col).cast(nw.String).alias(key))
            keys.append(key)
            temp.append(key)
        else:
            keys.append(col)

    return (
        df.with_row_index(order)
        .sort(
            [*keys, order],
            descending=[*descending, False],
            nulls_last=nulls_last,
        )
        .drop(order, *temp)
    )


def _hashable(value: Any) -> Any:
    try:
        hash(value)
    except TypeError:
        return repr(value)
    return value


def unique_rows(
    df: DataFrame, subset: Sequence[str] | None = None
) -> DataFrame:
    """
    Keep the first row for each distinct key

    Parameters
    ----------
    df :
        Dataframe to deduplicate.
    subset :
        Columns that form the key. By default, use all columns.
        Normalise the keys first if NaNs and nulls should compare
        equal across backends.

    Returns
    -------
    :
        A dataframe on the original backend with all columns in place
        and the retained rows in input order. For object keys, compare
        unhashable values by their representations.
    """
    cols = list(subset) if subset is not None else df.columns
    if not any(df.schema[c] == nw.Object for c in cols):
        return df.unique(cols, keep="first", maintain_order=True)

    seen = set()
    keep = np.zeros(len(df), dtype=bool)
    rows = zip(*(df[c].to_list() for c in cols))
    for i, row in enumerate(rows):
        key = tuple(_hashable(v) for v in row)
        if key not in seen:
            seen.add(key)
            keep[i] = True
    return filter_rows(df, keep)


def row_dict(df: DataFrame, i: int) -> dict[str, Any]:
    """
    Read a row as a mapping from column names to values

    Parameters
    ----------
    df :
        Dataframe to read.
    i :
        Zero-based row position. Pandas and Polars also accept negative
        positions counted from the end.

    Returns
    -------
    :
        The row values keyed by name in column order.

    Raises
    ------
    IndexError
        If the position falls outside the dataframe or the backend
        does not support a negative position.
    """
    if not -len(df) <= i < len(df):
        raise IndexError(f"Row {i} is out of range.")
    return dict(zip(df.columns, df.row(i)))
