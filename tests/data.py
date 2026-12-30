"""
Shared plot inputs for the selected test backend
"""

import os
from typing import TYPE_CHECKING, Literal

from plotnine.data import load_dataset

if TYPE_CHECKING:
    import pandas as pd
    import polars as pl

backend: Literal["pandas", "polars"]
if os.environ.get("PLOTNINE_TEST_BACKEND") == "polars":
    from polars import DataFrame as DataFrame

    backend = "polars"
else:
    from pandas import DataFrame as DataFrame

    backend = "pandas"

mtcars = load_dataset("mtcars", backend=backend)
mpg = load_dataset("mpg", backend=backend)
faithfuld = load_dataset("faithfuld", backend=backend)


def categorical(
    values: list[str | None], *, ordered: bool = False
) -> "pd.Categorical | pl.Series":
    """
    Create a categorical column in the selected library

    Parameters
    ----------
    values :
        Labels, with `None` for missing values.
    ordered :
        Give the labels a lexical order for ordinal scales.
    """
    if backend == "polars":
        import polars as pl

        levels = sorted({v for v in values if v is not None})
        return pl.Series(
            values, dtype=pl.Enum(levels) if ordered else pl.Categorical
        )

    import pandas as pd

    return pd.Categorical(values, ordered=ordered)
