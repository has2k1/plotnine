"""
Evaluation of individual mapping expressions

Plotnine evaluates a Narwhals expression directly against the dataframe.
In a string expression, Python looks up names in the dataframe first,
then in the caller's environment.

Dataframe libraries differ in how they support arithmetic, comparisons
and reductions. Plotnine rewrites the syntax tree of a mapping so that
Narwhals handles recognised operations on columns. Python still controls
the order of evaluation and which branches run.

For example, in `aes(y="f(x - x.mean())")`, the mean is a scalar.
Subtracting it from `x` gives a centred column. Python calls `f` once
with that column as a pandas or Polars `Series` or a PyArrow
`ChunkedArray`. If `f` raises an exception, the call is never retried.

Different plots can bind the same name to different functions. Each
time plotnine evaluates `np.log(x)`, it checks whether `np.log` is
NumPy's logarithm. If the caller supplied a different function, Python
calls it with the native column.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from functools import lru_cache, partial
from typing import TYPE_CHECKING, Any

import narwhals as nw
import numpy as np
from narwhals import Implementation

from .. import _frame as frame
from ..exceptions import PlotnineError
from ._env import StackedLookup
from ._eval_environment import Categorical, Categories, factor, reorder

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from plotnine._frame import DataFrame, Series

    from ._env import Environment

__all__ = ("eval_narwhals", "eval_string", "root_column")

_TPL_EVAL_FAIL = """\
Could not evaluate the '{}' mapping: '{}' \
(original error: {})"""


def eval_narwhals(expr: nw.Expr, data: DataFrame, ae: str) -> Series:
    """
    Evaluate a Narwhals expression and name the result for the aesthetic

    Parameters
    ----------
    expr :
        Expression for a single output column, such as `nw.col("x") * 2`.
    data :
        Dataframe that supplies the columns referenced by `expr`.
    ae :
        Aesthetic name to give the result, such as `"y"`.
    """
    try:
        return data.select(expr.alias(ae))[ae]
    except (
        ArithmeticError,
        AttributeError,
        KeyError,
        NotImplementedError,
        TypeError,
        ValueError,
    ) as e:
        raise PlotnineError(_TPL_EVAL_FAIL.format(ae, expr, e)) from e


def eval_string(
    expr: str,
    data: DataFrame,
    env: Environment,
    ae: str,
    sources: Mapping[str, Categories] | None = None,
) -> Any:
    """
    Evaluate a mapping once with native columns and caller variables

    Parameters
    ----------
    expr :
        Python expression to evaluate, such as `"f(x + 1)"`.
    data :
        Dataframe whose columns are available by name in `expr`.
        Column names take precedence over names in `env`.
    env :
        Environment that supplies caller variables, functions and
        mapping helpers.
    ae :
        Aesthetic name or facet expression used in error messages.
    sources :
        Original levels and ordinal status for columns passed to
        `factor` or `reorder`.
    """
    try:
        code = _compile_mapping_expr(expr)
    except SyntaxError as e:
        raise PlotnineError(_TPL_EVAL_FAIL.format(ae, expr, e)) from e

    namespace = _CategoricalNamespace(data, env, sources or {})
    try:
        return eval(code, _OPERATIONS.copy(), namespace)
    except NameError as e:
        # A missing mapping variable can be absent from a facet layer.
        # A NameError inside a callback belongs to the caller.
        tb = e.__traceback__
        while tb and tb.tb_next:
            tb = tb.tb_next
        if tb and tb.tb_frame.f_code is not code:
            raise
        raise PlotnineError(_TPL_EVAL_FAIL.format(ae, expr, e)) from e


def root_column(expr: nw.Expr, *, direct_only: bool = False) -> str | None:
    """
    Identify the single column at the start of a Narwhals expression

    Parameters
    ----------
    expr :
        Expression to inspect without evaluating it.
    direct_only :
        Allow only aliases after the column selection. An alias keeps
        the original factor keys and level order.

    Returns
    -------
    :
        The original name when the expression starts with a single
        column and meets the `direct_only` condition. Otherwise, `None`.
    """
    nodes = expr._nodes
    if not nodes or nodes[0].name != "col":
        return None
    if direct_only and any(node.name != "alias" for node in nodes[1:]):
        return None
    match nodes[0].kwargs.get("names"):
        case [str() as column]:
            return column
    return None


class _CategoricalNamespace(StackedLookup):
    """Mapping namespace with the layer backend and original levels"""

    def __init__(
        self,
        data: DataFrame,
        env: Environment,
        sources: Mapping[str, Categories],
    ) -> None:
        super().__init__([_OPERATIONS, _NativeColumns(data), env.namespace])
        self._backend = data.implementation
        self._sources = {k: sources[k] for k in data.columns if k in sources}
        self._inputs: list[tuple[Any, Categories]] = []

    def __getitem__(self, key: str) -> Any:
        """Bind plotnine's categorical helpers to the current columns"""
        value = super().__getitem__(key)
        if value is factor:
            return self._factor
        if value is reorder:
            return self._reorder
        if key in self._sources and key not in self._dict:
            self._inputs.append((value, self._sources[key]))
        return value

    def _categorical(self, value: Any) -> Any:
        """Use the layer backend for values without their own series"""
        if isinstance(value, (Categorical, nw.Expr)):
            return value
        s = frame.as_series(value)
        if s is None:
            if isinstance(value, (int, float, str)):
                value = [value]
            return frame.series(value, backend=self._backend)
        for native, categories in self._inputs:
            if value is native:
                return Categorical(s, categories)
        return s

    def _factor(self, values: Any, *args: Any, **kwargs: Any) -> Categorical:
        return factor(self._categorical(values), *args, **kwargs)

    def _reorder(self, x: Any, *args: Any, **kwargs: Any) -> Categorical:
        return reorder(self._categorical(x), *args, **kwargs)


class _NativeColumns(Mapping[str, Any]):
    """Native columns available by name in a mapping"""

    def __init__(self, data: DataFrame) -> None:
        """Make column names available without reading the columns"""
        self._data = data
        self._lookup = set(data.columns)

    def __getitem__(self, key: str) -> Any:
        """
        Return the native column named by `key`

        Expose pandas geometry columns as `GeoSeries` so expressions can
        use spatial methods. Raise `KeyError` for an unknown name so
        lookup can continue in the caller's environment.
        """
        if key not in self._lookup:
            raise KeyError(key)
        native = self._data[key].to_native()
        if (
            self._data.implementation == Implementation.PANDAS
            and native.dtype.name == "geometry"
        ):
            import geopandas as gpd

            return gpd.GeoSeries(native)
        return native

    def __iter__(self) -> Iterator[str]:
        """Iterate over column names in dataframe order"""
        return iter(self._data.columns)

    def __len__(self) -> int:
        """Return the number of columns available by name"""
        return len(self._data.columns)


_NUMPY_FUNCTIONS = (
    (np.abs, "abs"),
    (np.ceil, "ceil"),
    (np.cos, "cos"),
    (np.exp, "exp"),
    (np.floor, "floor"),
    (np.log, "log"),
    (np.sin, "sin"),
    (np.sqrt, "sqrt"),
    (np.max, "max"),
    (np.mean, "mean"),
    (np.min, "min"),
    (np.sum, "sum"),
)
_COLUMN_METHODS = {name for _, name in _NUMPY_FUNCTIONS} | {
    "cum_max",
    "cum_min",
    "cum_prod",
    "cum_sum",
    "median",
    "std",
    "var",
}


def _operand(value: Any) -> Any:
    """Wrap native columns as Narwhals series for column operations"""
    series = frame.as_series(value)
    return value if series is None else series


def _native(value: Any) -> Any:
    """Unwrap Narwhals series and leave scalar results unchanged"""
    return value.to_native() if isinstance(value, nw.Series) else value


def _apply_numpy(func: Any, method: str, value: Any) -> Any:
    """
    Apply the equivalent Narwhals method to a column

    Return column results in the dataframe's native format. For other
    inputs, such as scalars and arrays, call the NumPy function directly.
    """
    if (series := frame.as_series(value)) is None:
        return func(value)
    return _native(getattr(series, method)())


def _resolve(func: Any) -> Any:
    """Adapt recognised NumPy functions without probing user callables"""
    for numpy_func, method in _NUMPY_FUNCTIONS:
        if func is numpy_func:
            return partial(_apply_numpy, func, method)
    return func


# These names cannot occur as identifiers in the original expression.
_OPERATIONS = {
    "<operand>": _operand,
    "<native>": _native,
    "<resolve>": _resolve,
}


def _call(name: str, arg: ast.expr) -> ast.Call:
    """Build a syntax tree node for the call `name(arg)`"""
    return ast.Call(
        func=ast.Name(id=name, ctx=ast.Load()), args=[arg], keywords=[]
    )


class _ColumnOperations(ast.NodeTransformer):
    """
    Arithmetic and recognised calls on native columns

    In `f(x + 1)`, only the addition needs a common column API.
    Convert its result back to a native column before calling `f`.
    Python decides which calls to execute and in what order.
    """

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        """
        Adapt binary arithmetic and bitwise operations for columns

        Let the original operands handle matrix multiplication and
        bit shifts.
        """
        self.generic_visit(node)
        if isinstance(node.op, (ast.MatMult, ast.LShift, ast.RShift)):
            return node
        node.left = _call("<operand>", node.left)
        node.right = _call("<operand>", node.right)
        return _call("<native>", node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        """Adapt unary minus (`-x`) and inversion (`~x`) for columns"""
        self.generic_visit(node)
        if not isinstance(node.op, (ast.USub, ast.Invert)):
            return node
        node.operand = _call("<operand>", node.operand)
        return _call("<native>", node)

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        """
        Adapt a single equality or ordering comparison for columns

        Leave identity tests, membership tests and chained comparisons
        to Python. A chain such as `0 < x < 1` requires a truth test on
        the first comparison before Python evaluates the second.
        """
        self.generic_visit(node)
        if len(node.ops) != 1 or not isinstance(
            node.ops[0], (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
        ):
            return node
        node.left = _call("<operand>", node.left)
        node.comparators[0] = _call("<operand>", node.comparators[0])
        return _call("<native>", node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        """
        Adapt column methods and resolve NumPy functions at runtime

        For recognised methods with no arguments, such as `x.mean()`,
        wrap the column before calling the method. For calls with one
        positional argument, such as `f(x)`, the current plot determines
        whether `f` refers to a recognised NumPy function. Leave calls
        with keyword or unpacked arguments to Python.
        """
        self.generic_visit(node)
        if node.keywords:
            return node
        if (
            not node.args
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _COLUMN_METHODS
        ):
            node.func.value = _call("<operand>", node.func.value)
            return _call("<native>", node)
        if len(node.args) == 1 and not isinstance(node.args[0], ast.Starred):
            # The same source can refer to different functions in each plot.
            node.func = _call("<resolve>", node.func)
        return node


@lru_cache(maxsize=256)
def _compile_mapping_expr(source: str) -> CodeType:
    """
    Compile a string mapping with support for column operations

    Rewrite the syntax tree before compiling the expression. Each
    evaluation resolves names in the current plot, so two plots can
    reuse the compiled code for `f(x + 1)` even when both `f` and `x`
    differ.
    """
    filename = "<string-expression>"
    tree = ast.parse(source, filename, mode="eval")
    _ColumnOperations().visit(tree)
    # New nodes need source locations before Python can compile the tree.
    return compile(ast.fix_missing_locations(tree), filename, "eval")
