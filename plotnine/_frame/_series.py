"""
Series construction, dtype inference and categorical storage

Mappings choose the levels and their ordinal status. On backends that
require strings, distinct labels keep keys such as `1` and `"1"` separate.
"""

from __future__ import annotations

import datetime
import numbers
from collections.abc import Sequence
from typing import TYPE_CHECKING

import narwhals as nw
import numpy as np
from narwhals import Implementation
from narwhals.dependencies import get_pandas

from ._arrays import as_series, multitype_sort

if TYPE_CHECKING:
    from typing import Any

    from narwhals.typing import IntoDType

    from ._backend import Series


# Keep sequences of `None` discrete. Polars would infer a null column
# that NumPy converts to floating point NaNs.
_ALL_MISSING: Any = object()


def _infer_object_values(
    values: Any, backend: Implementation
) -> IntoDType | None:
    """
    Infer a Narwhals dtype for values in a Python sequence

    Return `None` to leave inference to the backend.
    """
    types = set(map(type, values))
    types.discard(type(None))
    if not types:
        return _ALL_MISSING if len(values) else None
    if types == {datetime.date} and backend.is_pandas_like():
        # pandas stores plain dates as objects, which train a discrete scale.
        return nw.Datetime("us")

    strings = {t for t in types if issubclass(t, str)}
    others = types - strings
    if strings:
        if not others:
            return nw.String
        # NaNs among strings represent missing labels.
        if all(issubclass(t, (float, np.floating)) for t in others) and all(
            np.isnan(v) for v in values if isinstance(v, (float, np.floating))
        ):
            return nw.String
        return nw.Object

    scalar_types = (
        numbers.Number,
        np.generic,
        datetime.date,
        datetime.timedelta,
    )
    if not all(issubclass(t, scalar_types) for t in others):
        return nw.Object

    if len(others) > 1:
        # Polars can infer an integer dtype from the first value.
        kinds = {np.dtype(t).kind for t in others}
        if {"f"} < kinds <= {"i", "u", "f"}:
            return nw.Float64
    return None


def _clean_strings(values: Sequence[Any]) -> list[Any]:
    """
    Replace NaN with None in a sequence of strings
    """
    return [
        None if (isinstance(v, float) and np.isnan(v)) else v for v in values
    ]


def series(
    values: Any,
    name: str = "",
    *,
    backend: Implementation,
    dtype: IntoDType | None = None,
) -> Series:
    """
    Construct a column on the requested backend

    Parameters
    ----------
    values :
        A native or wrapped series, a NumPy array or an iterable of
        values. Multidimensional arrays are flattened in row order.
    name :
        Column name. The default is an empty string.
    backend :
        Library that will hold the column.
    dtype :
        Target dtype. By default, use the input series' dtype where
        possible or infer a dtype from the values.

    Returns
    -------
    :
        A Narwhals series on `backend` in input order. When a
        categorical column changes backend, its levels determine how
        the destination library stores the values.
    """
    if (s := as_series(values)) is not None:
        if s.implementation != backend:
            if is_categorical(s):
                s = categorical(
                    s,
                    levels(s),
                    ordered=is_ordinal(s),
                    name=name,
                    backend=backend,
                )
            elif (
                backend.is_pandas_like()
                and (s.dtype.is_integer() or s.dtype == nw.Boolean)
                and s.null_count()
            ):
                import pandas as pd

                pandas_dtype = (
                    "boolean" if s.dtype == nw.Boolean else str(s.dtype)
                )
                s = nw.from_native(
                    pd.Series(s.to_list(), dtype=pandas_dtype),
                    series_only=True,
                )
            else:
                if s.implementation.is_pandas_like():
                    # Object storage keeps nullable integers exact above 2**53.
                    values = (
                        s.to_native()
                        .to_numpy(dtype=object, na_value=None)
                        .tolist()
                    )
                else:
                    values = s.to_list()
                s = series(values, name, backend=backend, dtype=s.dtype)
        if s.name != name:
            s = s.alias(name)
        return s.cast(dtype) if dtype is not None else s

    if (pd := get_pandas()) is not None and isinstance(
        values, (pd.api.extensions.ExtensionArray, pd.Index)
    ):
        if backend.is_pandas_like() or isinstance(values, pd.Categorical):
            pds = pd.Series(values, name=name)
            return series(pds, name, backend=backend, dtype=dtype)
        values = np.asarray(values)

    if isinstance(values, np.ndarray):
        if values.ndim != 1:
            values = values.ravel()
        if values.dtype.kind == "O" and dtype is None:
            values = list(values)
        elif values.dtype.kind == "U" and dtype is None:
            dtype = nw.String
    elif not isinstance(values, Sequence):
        values = list(values)

    if not isinstance(values, np.ndarray) and dtype is None:
        dtype = _infer_object_values(values, backend)
        if dtype == nw.String:
            values = _clean_strings(values)

    if dtype is _ALL_MISSING:
        dtype = nw.Object if backend.is_pandas_like() else nw.String

    if dtype == nw.Object:
        # Polars object columns need the native constructor.
        if backend == Implementation.POLARS:
            import polars as pl

            return nw.from_native(
                pl.Series(name, list(values), dtype=pl.Object),
                series_only=True,
            )
        else:
            arr = np.empty(len(values), dtype=object)
            arr[:] = list(values)
            return nw.new_series(name, arr, backend=backend)  # pyright: ignore[reportArgumentType]

    if (
        backend == Implementation.POLARS
        and isinstance(values, np.ndarray)
        and values.dtype.kind in "Mm"
    ):
        unit = np.datetime_data(values.dtype)[0]
        if unit not in ("ns", "us", "ms"):
            # Coarse units fit a wider range in milliseconds.
            unit = "ns" if unit in ("ps", "fs", "as") else "ms"
        target = f"{values.dtype.kind}8[{unit}]"
        if values.dtype != target:
            # A round trip detects silent overflow on older NumPy versions.
            converted = values.astype(target)
            if not np.array_equal(
                converted.astype(values.dtype), values, equal_nan=True
            ):
                raise OverflowError(
                    "Polars cannot represent these values exactly."
                )
            values = converted

    return nw.new_series(name, values, dtype, backend=backend)  # pyright: ignore[reportArgumentType]


def categorical(
    values: Any,
    categories: Sequence[Any] | None = None,
    ordered: bool = False,
    *,
    name: str = "",
    backend: Implementation,
) -> Series:
    """
    Encode values as a categorical column

    Parameters
    ----------
    values :
        Values to encode. Values outside the chosen levels become missing.
    categories :
        Levels in the desired order. By default, use the levels
        available on the destination backend or the sorted distinct
        non-missing values.
    ordered :
        Whether pandas and PyArrow treat the levels as ordinal. Other
        backends use the order supported by their storage format.
    name :
        Column name. The default is an empty string.
    backend :
        Library that will hold the column.

    Returns
    -------
    :
        A Narwhals series on `backend`. Pandas keeps the original keys.
        PyArrow preserves all levels in a dictionary. Other backends
        store distinct labels in an enum where supported, or in a
        categorical column that may omit unused levels.
    """
    if isinstance(values, nw.Series) and values.implementation != backend:
        values = values.to_list()

    if categories is None:
        s = (
            values
            if isinstance(values, nw.Series)
            else series(values, backend=backend)
        )
        categories = levels(s)

    if backend.is_pandas_like():
        import pandas as pd

        if isinstance(values, nw.Series):
            values = values.to_native()
        cat = pd.Categorical(values, categories=categories, ordered=ordered)
        return series(pd.Series(cat, name=name), name, backend=backend)

    if isinstance(values, nw.Series):
        values = values.to_list()
    elif isinstance(values, np.ndarray):
        values = values.tolist()

    str_categories = _category_labels(categories)
    if backend == Implementation.PYARROW:
        import pyarrow as pa

        # Dictionary encoding by appearance would lose the declared order.
        codes = {v: i for i, v in enumerate(categories)}
        indices = pa.array([codes.get(v) for v in values], type=pa.int32())
        dictionary = pa.array(str_categories, type=pa.string())
        array = pa.DictionaryArray.from_arrays(
            indices, dictionary, ordered=ordered
        )
        return nw.new_series(name, array, backend=backend)

    lookup = dict(zip(categories, str_categories))
    str_values = [
        lookup.get(v) if v is not None and v == v else None  # noqa: PLR0124
        for v in values
    ]
    s = series(str_values, name, backend=backend, dtype=nw.String)
    try:
        s = s.cast(nw.Enum(str_categories))
    except NotImplementedError:
        return s.cast(nw.Categorical)

    return s


def _category_labels(categories: Sequence[Any]) -> list[str]:
    """Give each level a distinct label for string storage"""
    labels = [str(c) for c in categories]
    if len(set(labels)) != len(labels):
        # Distinct keys such as 1 and "1" can have the same spelling.
        return [str(i) for i in range(len(categories))]
    return labels


def category_values(s: Series, categories: Sequence[Any]) -> list[Any]:
    """
    Recover the category keys for the current rows

    Parameters
    ----------
    s :
        Categorical column containing the original keys or their labels.
    categories :
        Original keys in the order used to encode the column. This
        order distinguishes keys with the same spelling, such as
        `1` and `"1"`.

    Returns
    -------
    :
        The keys in row order. Missing values and labels without a
        matching key pass through unchanged.
    """
    values = s.to_list()
    if s.implementation.is_pandas_like() or all(
        isinstance(c, str) for c in categories
    ):
        return values
    lookup = dict(zip(_category_labels(categories), categories))
    return [lookup.get(v, v) for v in values]


def levels(s: Series) -> list[Any]:
    """
    List the levels of a discrete column in order

    Parameters
    ----------
    s :
        Column whose levels determine the order of discrete values.

    Returns
    -------
    :
        Declared levels for enums and pandas categoricals, including
        unused levels. Arrow dictionaries contribute their levels in
        chunk order, keeping the first occurrence of each key. For
        other columns, sort distinct non-missing values, grouping by
        type when the values cannot be compared directly.
    """
    dtype = s.dtype
    if isinstance(dtype, nw.Enum):
        return list(dtype.categories)

    if dtype == nw.Categorical:
        if s.implementation.is_pandas_like():
            return list(s.to_native().cat.categories)
        if s.implementation == Implementation.PYARROW:
            chunks = s.to_native().chunks
            return list(
                dict.fromkeys(
                    v for chunk in chunks for v in chunk.dictionary.to_pylist()
                )
            )

    uniq = [v for v in s.drop_nulls().unique().to_list() if v == v]
    try:
        return sorted(uniq)
    except TypeError:
        return multitype_sort(uniq)


def is_categorical(s: Series) -> bool:
    """
    Check whether a column stores categorical values

    Parameters
    ----------
    s :
        Column to inspect.

    Returns
    -------
    :
        `True` for enums and categorical columns, whether or not the
        levels have an ordinal interpretation.
    """
    return isinstance(s.dtype, nw.Enum) or s.dtype == nw.Categorical


def is_ordinal(s: Series) -> bool:
    """
    Check whether the storage dtype declares an order

    Parameters
    ----------
    s :
        Column to inspect independently of the mapping that created it.

    Returns
    -------
    :
        `True` for enums and ordered Arrow dictionaries. An enum can
        also store the labels of a nominal mapping.
    """
    if (
        s.implementation == Implementation.PYARROW
        and s.dtype == nw.Categorical
    ):
        return s.to_native().type.ordered
    return isinstance(s.dtype, nw.Enum)
