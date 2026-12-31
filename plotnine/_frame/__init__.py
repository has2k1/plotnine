"""
Dataframe operations for eager Narwhals backends

This package gives plotting code consistent rules for handling
missing values and ordering groups across dataframe libraries.

Layers in the same plot can use different backends. Dataframe
operations therefore preserve the input backend by default and let
callers choose when to convert data. For example, a facet shares one
panel layout across layers. To match rows to panels, it converts the
layout to each layer's backend.
"""

from typing import TYPE_CHECKING

from ._arrays import as_series, dtype_kind, multitype_sort, to_numpy
from ._backend import backend_of, default_backend, is_frame, normalise, wrap
from ._combine import concat, inner_join
from ._construction import assign, new, to_backend
from ._grouping import group_apply, group_indices, group_sort_key, group_split
from ._missing import (
    is_finite,
    is_missing,
    is_missing_scalar,
    normalise_keys,
    numpy_missing_mask,
)
from ._rows import filter_rows, row_dict, sort, take, unique_rows
from ._series import (
    categorical,
    category_values,
    is_categorical,
    is_ordinal,
    levels,
    series,
)

if TYPE_CHECKING:
    from ._backend import DataFrame as DataFrame
    from ._backend import Series as Series

__all__ = (
    "as_series",
    "assign",
    "backend_of",
    "categorical",
    "category_values",
    "concat",
    "default_backend",
    "dtype_kind",
    "filter_rows",
    "group_apply",
    "group_indices",
    "group_sort_key",
    "group_split",
    "inner_join",
    "is_categorical",
    "is_finite",
    "is_frame",
    "is_missing",
    "is_missing_scalar",
    "is_ordinal",
    "levels",
    "multitype_sort",
    "new",
    "normalise",
    "normalise_keys",
    "numpy_missing_mask",
    "row_dict",
    "series",
    "sort",
    "take",
    "to_backend",
    "to_numpy",
    "unique_rows",
    "wrap",
)
