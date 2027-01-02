from __future__ import annotations

import typing

import numpy as np

from .. import _frame as frame
from ..doctools import document
from ..exceptions import PlotnineError
from ..mapping.evaluation import after_stat
from ..scales.scale_continuous import scale_continuous
from .stat import stat

if typing.TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from plotnine._frame import DataFrame
    from plotnine.iapi import pos_scales
    from plotnine.mapping import aes
    from plotnine.typing import DataLike, FloatArrayLike


@document
class stat_function(stat):
    """
    Superimpose a function onto a plot

    {usage}

    Parameters
    ----------
    {common_parameters}
    fun : callable
        Function to evaluate.
    n : int, default=101
        Number of points at which to evaluate the function.
    xlim : tuple, default=None
        `x` limits for the range. The default depends on
        the `x` aesthetic. There is not an `x` aesthetic
        then the `xlim` must be provided.
    args : tuple[Any] | dict[str, Any] | None, default=None
        Arguments to pass to `fun`.

    See Also
    --------
    plotnine.geom_path : The default `geom` for this `stat`.
    """

    _aesthetics_doc = """
    {aesthetics_table}

    **Options for computed aesthetics**

    ```python
    "x"   # x points at which the function is evaluated
    "fx"  # points evaluated at each x
    ```

    """

    DEFAULT_PARAMS = {
        "geom": "path",
        "fun": None,
        "n": 101,
        "args": None,
        "xlim": None,
    }

    DEFAULT_AES = {"y": after_stat("fx")}
    CREATES = {"fx"}

    def __init__(
        self,
        mapping: aes | None = None,
        data: DataLike | None = None,
        **kwargs: object,
    ) -> None:
        if data is None:

            def _data_func(data: Any) -> Any:
                df = frame.normalise(data)
                if not len(df):
                    df = frame.new({"group": [1]}, backend=df.implementation)
                return df.to_native()

            data = _data_func

        super().__init__(mapping, data, **kwargs)

    def setup_params(self, data: DataFrame) -> None:
        if not callable(self.params["fun"]):
            raise PlotnineError(
                "stat_function requires parameter 'fun' to be "
                "a function or any other callable object"
            )

    def compute_group(self, data: DataFrame, scales: pos_scales) -> DataFrame:
        old_fun: Callable[..., FloatArrayLike] = self.params["fun"]
        n = self.params["n"]
        args = self.params["args"]
        xlim = self.params["xlim"]
        range_x = scales.x.dimension((0, 0)) if xlim is None else xlim
        if xlim is not None and isinstance(scales.x, scale_continuous):
            range_x = scales.x.transform(xlim)

        if isinstance(args, (list, tuple)):

            def fun(x):
                return old_fun(x, *args)

        elif isinstance(args, dict):

            def fun(x):
                return old_fun(x, **args)

        elif args is not None:

            def fun(x):
                return old_fun(x, args)

        else:

            def fun(x):
                return old_fun(x)

        x = np.linspace(range_x[0], range_x[1], n)

        # Evaluate in data space but return positions in scale space.
        x_data = x
        if isinstance(scales.x, scale_continuous):
            x_data = scales.x.inverse(x)

        # We know these can handle array_likes
        if isinstance(old_fun, (np.ufunc, np.vectorize)):
            fx = fun(x_data)
        else:
            fx = [fun(val) for val in x_data]

        return frame.new({"x": x, "fx": fx}, backend=data.implementation)
