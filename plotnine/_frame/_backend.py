"""
Backend selection and preparation of native dataframes for plotting

Wrapping preserves the labels that layer callbacks see. Normalisation
prepares the returned data for positional row access.
"""

from __future__ import annotations

from contextlib import suppress
from functools import cache
from typing import TYPE_CHECKING

import narwhals as nw
from narwhals import Implementation
from narwhals.dependencies import get_pandas

from .._dependencies import is_installed

if TYPE_CHECKING:
    from typing import Any

    DataFrame = nw.DataFrame[Any]
    Series = nw.Series[Any]


@cache
def default_backend() -> Implementation:
    """
    Choose a backend for data generated without an input dataframe

    Returns
    -------
    :
        Polars if installed, otherwise pandas. The choice is cached
        for subsequent calls.

    Raises
    ------
    ImportError
        If neither Polars nor pandas is installed.
    """
    if is_installed("polars"):
        return Implementation.POLARS
    if is_installed("pandas"):
        return Implementation.PANDAS
    raise ImportError(
        "This operation requires pandas or Polars. "
        "Install 'plotnine[pandas]' or 'plotnine[polars]'."
    )


def backend_of(obj: Any) -> Implementation:
    """
    Identify the backend of a dataframe or series

    Parameters
    ----------
    obj :
        Native or wrapped data, or values without a backend.

    Returns
    -------
    :
        The backend that owns the data. For objects that require
        conversion through `to_pandas`, select pandas without fetching
        the data. For other inputs, use the default backend.

    Raises
    ------
    ImportError
        If the input has no backend and neither Polars nor pandas
        is installed.
    """
    if isinstance(obj, (nw.DataFrame, nw.Series)):
        return obj.implementation
    with suppress(TypeError):
        return nw.from_native(
            obj, eager_only=True, allow_series=True
        ).implementation
    if hasattr(obj, "to_pandas"):
        return Implementation.PANDAS
    return default_backend()


def is_frame(obj: Any) -> bool:
    """
    Check whether Narwhals recognises an eager dataframe

    Parameters
    ----------
    obj :
        Object to check before accepting it as layer data.

    Returns
    -------
    :
        `True` for a wrapped dataframe or a native dataframe that
        Narwhals can wrap directly. A `to_pandas` method alone does
        not qualify.
    """
    if isinstance(obj, nw.DataFrame):
        return True
    try:
        nw.from_native(obj, eager_only=True)
    except TypeError:
        return False
    return True


def wrap(data: Any) -> DataFrame:
    """
    Wrap data for a layer callback without changing labels or dtypes

    Parameters
    ----------
    data :
        Input data. For grouped pandas data, use the underlying
        dataframe. If Narwhals cannot wrap the input directly, try its
        `to_pandas` method.

    Returns
    -------
    :
        A Narwhals dataframe on the input backend, or on pandas after
        conversion. The callback can read the original row and column
        labels from the native dataframe.

    Raises
    ------
    TypeError
        If the input cannot be wrapped or converted to a dataframe.
    """
    if (pd := get_pandas()) is not None and isinstance(
        data, pd.core.groupby.DataFrameGroupBy
    ):
        data = data.obj

    try:
        return nw.from_native(data, eager_only=True)
    except TypeError:
        if hasattr(data, "to_pandas"):
            return wrap(data.to_pandas())
        raise


def normalise(data: Any) -> DataFrame:
    """
    Prepare native data for plotting by row position

    Parameters
    ----------
    data :
        Data accepted by `wrap`. A Narwhals dataframe is assumed to
        be ready for plotting and passes through unchanged.

    Returns
    -------
    :
        A Narwhals dataframe on the backend chosen by `wrap`. Native
        pandas data gets a zero-based index and string column names.
        Untyped columns containing only nulls become float columns.

    Raises
    ------
    TypeError
        If the input cannot be wrapped or converted to a dataframe.
    """
    if isinstance(data, nw.DataFrame):
        return data

    df = wrap(data)
    if df.implementation.is_pandas_like():
        df = _normalise_pandas(df.to_native())
    return _null_columns_to_float(df)


def _normalise_pandas(data: Any) -> DataFrame:
    """
    Make a pandas-like dataframe safe for positional row access

    A zero-based index prevents pandas from aligning rows by their
    original labels, which may contain duplicates.
    """
    index = data.index
    if not (
        type(index).__name__ == "RangeIndex"
        and index.start == 0
        and index.step == 1
    ):
        data = data.reset_index(drop=True)
    if not all(isinstance(c, str) for c in data.columns):
        data = data.rename(columns=str)
    return nw.from_native(data, eager_only=True)


def _null_columns_to_float(df: DataFrame) -> DataFrame:
    """
    Give untyped null columns a continuous dtype
    """
    null_cols = [
        name
        for name, dtype in df.schema.items()
        if dtype == nw.Unknown and df[name].null_count() == len(df)
    ]
    if not null_cols:
        return df
    return df.with_columns(nw.col(c).cast(nw.Float64) for c in null_cols)
