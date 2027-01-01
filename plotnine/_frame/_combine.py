"""
Dataframe concatenation and inner joins

Concatenation aligns columns by name and promotes their dtypes.
Joins match rows on shared columns and keep the left dataframe's
backend and row order.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import narwhals as nw

from ._backend import _normalise_pandas
from ._construction import to_backend
from ._rows import _hashable, take
from ._series import series

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from typing import Any

    from ._backend import DataFrame


def _numeric_rank(dtype: Any) -> int:
    if dtype.is_float():
        return 2
    if dtype.is_integer():
        return 1
    if dtype == nw.Boolean:
        return 0
    return -1


def _supertype(dtypes: list[Any]) -> Any:
    """
    Choose a common dtype for columns stacked across dataframes
    """
    dtypes = [d for d in dtypes if d != nw.Unknown and str(d) != "Null"]
    if not dtypes:
        return None

    first = dtypes[0]
    if all(d == first for d in dtypes[1:]):
        return first

    ranks = [_numeric_rank(d) for d in dtypes]
    if min(ranks) >= 0:
        return nw.Float64 if max(ranks) == 2 else nw.Int64

    if any(d == nw.Object for d in dtypes):
        return nw.Object

    if all(d.is_temporal() for d in dtypes):
        return first

    return nw.String


def concat(frames: Iterable[DataFrame]) -> DataFrame:
    """
    Stack dataframes and align columns by name

    Parameters
    ----------
    frames :
        Dataframes on the same backend in the desired row order.
        Dataframes without columns are ignored.

    Returns
    -------
    :
        A dataframe on the shared backend with columns in first-seen
        order. Absent columns contain nulls and differing dtypes are
        promoted to a common dtype. A single dataframe with columns
        passes through unchanged.

    Raises
    ------
    ValueError
        If no input dataframe has any columns.
    """
    frames = [df for df in frames if len(df.columns)]
    if not frames:
        raise ValueError("No dataframes to concatenate")
    if len(frames) == 1:
        return frames[0]

    columns: dict[str, list[Any]] = {}
    for df in frames:
        for name, dtype in df.schema.items():
            columns.setdefault(name, []).append(dtype)

    impl = frames[0].implementation
    targets = {
        name: dt
        for name, dtypes in columns.items()
        if len(set(map(str, dtypes))) > 1
        and (dt := _supertype(dtypes)) is not None
    }

    if targets:
        aligned = []
        for df in frames:
            exprs = []
            for name, target in targets.items():
                if name not in df.columns:
                    continue
                dtype = df.schema[name]
                if dtype == target:
                    continue
                if target == nw.Object:
                    exprs.append(
                        series(
                            df[name].to_list(),
                            name,
                            backend=impl,
                            dtype=nw.Object,
                        )
                    )
                elif (
                    target == nw.String
                    and dtype
                    not in (
                        nw.String,
                        nw.Categorical,
                    )
                    and not isinstance(dtype, nw.Enum)
                ):
                    exprs.append(
                        series(
                            [None if v is None else str(v) for v in df[name]],
                            name,
                            backend=impl,
                            dtype=nw.String,
                        )
                    )
                else:
                    exprs.append(nw.col(name).cast(target))
            aligned.append(df.with_columns(*exprs) if exprs else df)
        frames = aligned

    df = nw.concat(frames, how="diagonal")
    if df.implementation.is_pandas_like():
        df = _normalise_pandas(df.to_native())
    return df


def inner_join(left: DataFrame, right: DataFrame) -> DataFrame:
    """
    Join small dataframes on all shared columns

    Parameters
    ----------
    left :
        Dataframe that determines the result's backend and row order.
    right :
        Dataframe that supplies matches and additional columns. Keys
        use Python equality, with unhashable values compared by their
        representations.

    Returns
    -------
    :
        One row per matching pair on the left backend. Each left row
        contributes its matches in right row order. Columns unique to
        `right` follow the left columns. Without shared columns there
        are no matches.
    """
    common = [c for c in left.columns if c in right.columns]

    def keys(df: DataFrame) -> Iterator[tuple[Any, ...]]:
        rows = zip(*(df[c].to_list() for c in common))
        return (tuple(_hashable(v) for v in row) for row in rows)

    lookup: dict[tuple[Any, ...], list[int]] = {}
    for j, key in enumerate(keys(right)):
        lookup.setdefault(key, []).append(j)

    left_idx, right_idx = [], []
    for i, key in enumerate(keys(left)):
        for j in lookup.get(key, []):
            left_idx.append(i)
            right_idx.append(j)

    result = take(left, left_idx)
    others = [c for c in right.columns if c not in common]
    if others:
        extra = to_backend(
            take(right.select(others), right_idx), left.implementation
        )
        result = nw.concat([result, extra], how="horizontal")
    return result
