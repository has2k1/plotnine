"""
Row groups and their positions in the original dataframe

Groups can follow key order or the order in which they first appear.
Rows within each group keep their input order.
"""

from __future__ import annotations

import numbers
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np

from ._combine import concat
from ._series import levels

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from typing import Any

    from ._backend import DataFrame


def group_sort_key(value: Any) -> tuple[int, Any]:
    """
    Build a comparison key for a group value

    Parameters
    ----------
    value :
        A single group label without a declared level order.

    Returns
    -------
    :
        A key that puts numbers and NumPy scalars first, then strings,
        then other values. Within each group the values sort naturally.
        `None` and Python floating point NaNs sort last and share a key.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return (3, 0)
    if isinstance(value, (numbers.Number, np.generic)):
        return (0, value)
    if isinstance(value, str):
        return (1, value)
    return (2, value)


def group_split(
    df: DataFrame,
    by: str | Sequence[str],
    drop_missing: bool = True,
    sort: bool = True,
) -> Iterator[tuple[tuple[Any, ...], DataFrame]]:
    """
    Split rows into groups of equal keys

    Parameters
    ----------
    df :
        Dataframe to split.
    by :
        One column name or the names of the columns that form each key.
    drop_missing :
        Exclude rows with null or NaN keys by default. Set to `False`
        to retain them. Normalise the keys first to group NaNs and
        nulls together on every backend.
    sort :
        Sort by key by default, following the level order for
        categorical columns. Set to `False` for first-seen order.

    Yields
    ------
    :
        Each observed key as a tuple in `by` order and its group
        dataframe on the original backend. Groups follow the requested
        order and rows within each group keep their input order.
    """
    by = [by] if isinstance(by, str) else list(by)
    if not len(df):
        return

    # NaN keys are missing, like nulls
    float_by = [col for col in by if df.schema[col].is_float()]
    if float_by and drop_missing:
        df = df.filter(
            ~nw.any_horizontal(
                *[nw.col(c).is_nan() for c in float_by], ignore_nulls=True
            )
        )

    level_lookup = {}
    for col in by:
        dtype = df.schema[col]
        if isinstance(dtype, nw.Enum) or dtype == nw.Categorical:
            level_lookup[col] = {v: i for i, v in enumerate(levels(df[col]))}

    def key(item: tuple[tuple[Any, ...], Any]) -> tuple[tuple[int, Any], ...]:
        return tuple(
            (0, level_lookup[col].get(v, -1))
            if col in level_lookup and v is not None
            else group_sort_key(v)
            for col, v in zip(by, item[0])
        )

    if not sort:
        row = "__plotnine_group_order__"
        groups = list(
            df.with_row_index(row).group_by(by, drop_null_keys=drop_missing)
        )
        groups.sort(key=lambda item: item[1][row].min())
        for k, gdf in groups:
            yield k, gdf.drop(row)
        return

    groups = list(df.group_by(by, drop_null_keys=drop_missing))
    groups.sort(key=key)
    yield from groups


def group_indices(
    df: DataFrame,
    by: str | Sequence[str],
    drop_missing: bool = True,
    sort: bool = True,
) -> list[np.ndarray]:
    """
    Find the row positions of each group

    Parameters
    ----------
    df :
        Dataframe whose rows are numbered from zero.
    by :
        One column name or the names of the columns that form each key.
    drop_missing :
        Omit rows with null or NaN keys by default. Set to `False`
        to include them in the groups.
    sort :
        Order groups by key by default, respecting categorical levels.
        Set to `False` to order groups by their first row.

    Returns
    -------
    :
        One NumPy array of positions per observed group in the requested
        group order. Positions within each group follow input order.
    """
    row = "__plotnine_row__"
    indexed = df.with_row_index(row)
    return [
        gdf[row].to_numpy()
        for _, gdf in group_split(indexed, by, drop_missing, sort)
    ]


def group_apply(
    df: DataFrame,
    by: str | Sequence[str],
    func: Callable[..., DataFrame],
    *args: Any,
    **kwargs: Any,
) -> DataFrame:
    """
    Apply a function to each group and stack the results

    Parameters
    ----------
    df :
        Dataframe to split. Rows with null or NaN keys are excluded.
    by :
        One column name or the names of the columns that form each key.
    func :
        Function that receives each group in its original row order
        and returns a dataframe. All results must share a backend.
    *args :
        Additional positional arguments to pass after the group.
    **kwargs :
        Keyword arguments to pass to `func`.

    Returns
    -------
    :
        The combined rows in sorted key order on the results' backend.
        Results without columns are ignored. If no result has columns,
        the empty output keeps the input schema and backend.
    """
    if not len(df):
        return df

    results = [func(gdf, *args, **kwargs) for _, gdf in group_split(df, by)]
    results = [r for r in results if r is not None and len(r.columns)]
    if not results:
        return df.head(0)
    return concat(results)
