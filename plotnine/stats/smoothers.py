from __future__ import annotations

import warnings
from contextlib import suppress
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .. import _frame as frame
from .._utils import get_valid_kwargs
from ..exceptions import PlotnineError, PlotnineWarning
from . import _formula
from ._ols import LeastSquaresResults, add_constant, fit_least_squares
from .stat import as_frame_of

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import statsmodels.api as sm
    from narwhals.typing import IntoDataFrame

    from plotnine._frame import DataFrame
    from plotnine.typing import FloatArray, FloatArrayLike, FloatSeries


def predictdf(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Make prediction on the data

    This is a general function responsible for dispatching
    to functions that do predictions for the specific models.
    """
    methods: dict[str, Callable[..., DataFrame]] = {
        "lm": lm,
        "ols": lm,
        "wls": lm,
        "rlm": rlm,
        "glm": glm,
        "gls": gls,
        "lowess": lowess,
        "loess": loess,
        "mavg": mavg,
        "gpr": gpr,
    }

    method: str | Callable[..., DataFrame | IntoDataFrame] = params["method"]

    if isinstance(method, str):
        try:
            smoother = methods[method]
        except KeyError as e:
            msg = f"Method should be one of {list(methods.keys())}"
            raise PlotnineError(msg) from e
        return smoother(data, xseq, params)

    if not callable(method):
        msg = (
            "'method' should either be a string or a function"
            "with the signature `func(data, xseq, params)`"
        )
        raise PlotnineError(msg)

    for smoother in methods.values():
        if method is smoother:
            return smoother(data, xseq, params)

    # A method from the user gets a native dataframe
    return as_frame_of(method(data.to_native(), xseq, params), data)


def _xyw(data: DataFrame) -> tuple[FloatArray, FloatArray, FloatArray | None]:
    """
    The x, y and weight values of the data
    """
    x = frame.to_numpy(data["x"])
    y = frame.to_numpy(data["y"])
    w = frame.to_numpy(data["weight"]) if "weight" in data.columns else None
    return x, y, w


def lm(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit OLS / WLS if data has weight
    """
    if params["formula"]:
        return lm_formula(data, xseq, params)

    x, y, weights = _xyw(data)
    if weights is not None and np.any(weights < 0):
        raise ValueError("All weights must be greater than zero.")

    X = add_constant(x)

    if params["method_args"]:
        # Arguments for the statsmodels model
        sm = _import_statsmodels("lm", "with method_args")
        klass = sm.OLS if weights is None else sm.WLS
        init_kwargs, fit_kwargs = separate_method_kwargs(
            params["method_args"], klass, klass.fit
        )
        if weights is not None:
            init_kwargs["weights"] = weights
        results = klass(y, X, **init_kwargs).fit(**fit_kwargs)
    else:
        results = fit_least_squares(y, X, weights)

    return _predict_linear(data, xseq, results, params)


def lm_formula(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit OLS / WLS using a formula
    """
    sm = _import_statsmodels("lm")
    import statsmodels.formula.api as smf

    eval_env = _formula.environment(params["environment"])
    formula = params["formula"]
    values = _formula.data(data)
    weights = values.get("weight")

    if weights is None:
        init_kwargs, fit_kwargs = separate_method_kwargs(
            params["method_args"], sm.OLS, sm.OLS.fit
        )
        model = smf.ols(formula, values, eval_env=eval_env, **init_kwargs)
    else:
        if np.any(weights < 0):
            raise ValueError("All weights must be greater than zero.")
        init_kwargs, fit_kwargs = separate_method_kwargs(
            params["method_args"], sm.OLS, sm.OLS.fit
        )
        model = smf.wls(
            formula, values, weights=weights, eval_env=eval_env, **init_kwargs
        )

    results = model.fit(**fit_kwargs)
    return _predict_linear(data, xseq, results, params)


def _predict_linear(
    data: DataFrame, xseq: FloatArrayLike, results: Any, params: dict[str, Any]
) -> DataFrame:
    """Predict the mean and optional confidence band for a linear fit"""
    predictors = (
        _formula.predictors(xseq) if params["formula"] else add_constant(xseq)
    )
    res = {"x": xseq}
    if params["formula"] and params["se"]:
        prediction = results.get_prediction(predictors)
        res["y"] = np.asarray(prediction.predicted_mean)
        res["se"] = np.asarray(prediction.se_mean)
    else:
        res["y"] = np.asarray(results.predict(predictors))
        if params["se"]:
            covariance = (
                results.covariance
                if isinstance(results, LeastSquaresResults)
                else results.cov_params()
            )
            res["se"] = _mean_se(np.asarray(predictors), covariance)

    if "se" in res:
        res["ymin"], res["ymax"] = tdist_ci(
            res["y"],
            results.df_resid,
            cast("FloatArray", res["se"]),
            params["level"],
        )
    return frame.new(res, backend=data.implementation)


def rlm(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit RLM
    """
    sm = _import_statsmodels("rlm")

    if params["formula"]:
        return rlm_formula(data, xseq, params)

    x, y, _ = _xyw(data)
    X = sm.add_constant(x)
    Xseq = sm.add_constant(xseq)

    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.RLM, sm.RLM.fit
    )
    model = sm.RLM(y, X, **init_kwargs)
    results = model.fit(**fit_kwargs)

    if params["se"]:
        warnings.warn(
            "Confidence intervals are not yet implemented for RLM smoothing.",
            PlotnineWarning,
        )

    return frame.new(
        {"x": xseq, "y": results.predict(Xseq)}, backend=data.implementation
    )


def rlm_formula(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit RLM using a formula
    """
    sm = _import_statsmodels("rlm")
    import statsmodels.formula.api as smf

    eval_env = _formula.environment(params["environment"])
    formula = params["formula"]
    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.RLM, sm.RLM.fit
    )
    model = smf.rlm(
        formula, _formula.data(data), eval_env=eval_env, **init_kwargs
    )
    results = model.fit(**fit_kwargs)
    y = np.asarray(results.predict(_formula.predictors(xseq)))

    if params["se"]:
        warnings.warn(
            "Confidence intervals are not yet implemented for RLM smoothing.",
            PlotnineWarning,
        )

    return frame.new({"x": xseq, "y": y}, backend=data.implementation)


def gls(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit GLS
    """
    sm = _import_statsmodels("gls")

    if params["formula"]:
        return gls_formula(data, xseq, params)

    x, y, _ = _xyw(data)
    X = sm.add_constant(x)

    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.OLS, sm.OLS.fit
    )
    model = sm.GLS(y, X, **init_kwargs)
    results = model.fit(**fit_kwargs)
    return _predict_linear(data, xseq, results, params)


def gls_formula(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit GLS using a formula
    """
    sm = _import_statsmodels("gls")
    import statsmodels.formula.api as smf

    eval_env = _formula.environment(params["environment"])
    formula = params["formula"]
    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.GLS, sm.GLS.fit
    )
    model = smf.gls(
        formula, _formula.data(data), eval_env=eval_env, **init_kwargs
    )
    results = model.fit(**fit_kwargs)
    return _predict_linear(data, xseq, results, params)


def glm(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit GLM
    """
    if params["formula"]:
        return glm_formula(data, xseq, params)

    x, y, _ = _xyw(data)
    X = add_constant(x)
    Xseq = add_constant(xseq)

    if not params["method_args"]:
        # The default Gaussian GLM has an identity link and normal intervals.
        results = fit_least_squares(y, X)
        res = {"x": xseq, "y": results.predict(Xseq)}
        if params["se"]:
            res["se"] = _mean_se(Xseq, results.covariance)
            res["ymin"], res["ymax"] = tdist_ci(
                res["y"], None, res["se"], params["level"]
            )
        return frame.new(res, backend=data.implementation)

    sm = _import_statsmodels("glm", "with method_args")
    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.GLM, sm.GLM.fit
    )

    if isinstance(family := init_kwargs.get("family"), str):
        init_kwargs["family"] = _glm_family(family)

    model = sm.GLM(y, X, **init_kwargs)
    results = model.fit(**fit_kwargs)
    res = {"x": xseq, "y": results.predict(Xseq)}

    if params["se"]:
        prediction = results.get_prediction(Xseq)
        res["se"] = np.asarray(prediction.se_mean)
        ci = prediction.conf_int(alpha=1 - params["level"])
        res["ymin"] = ci[:, 0]
        res["ymax"] = ci[:, 1]

    return frame.new(res, backend=data.implementation)


def glm_formula(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit with GLM formula
    """
    sm = _import_statsmodels("glm")
    import statsmodels.formula.api as smf

    eval_env = _formula.environment(params["environment"])
    init_kwargs, fit_kwargs = separate_method_kwargs(
        params["method_args"], sm.GLM, sm.GLM.fit
    )

    if isinstance(family := init_kwargs.get("family"), str):
        init_kwargs["family"] = _glm_family(family)

    model = smf.glm(
        params["formula"],
        _formula.data(data),
        eval_env=eval_env,
        **init_kwargs,
    )
    results = model.fit(**fit_kwargs)
    predictors = _formula.predictors(xseq)
    res = {"x": xseq, "y": np.asarray(results.predict(predictors))}

    if params["se"]:
        prediction = results.get_prediction(predictors)
        res["se"] = np.asarray(prediction.se_mean)
        ci = prediction.conf_int(alpha=1 - params["level"])
        res["ymin"] = ci[:, 0]
        res["ymax"] = ci[:, 1]
    return frame.new(res, backend=data.implementation)


def lowess(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Lowess fitting
    """
    sm = _import_statsmodels("lowess")

    for k in ("is_sorted", "return_sorted"):
        with suppress(KeyError):
            del params["method_args"][k]
            warnings.warn(f"Smoothing method argument: {k}, has been ignored.")

    x, y, _ = _xyw(data)
    result = sm.nonparametric.lowess(
        y,
        x,
        frac=params["span"],
        is_sorted=True,
        **params["method_args"],
    )

    if params["se"]:
        warnings.warn(
            "Confidence intervals are not yet implemented"
            " for lowess smoothings.",
            PlotnineWarning,
        )

    return frame.new(
        {"x": result[:, 0], "y": result[:, 1]}, backend=data.implementation
    )


def loess(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Loess smoothing
    """
    try:
        from skmisc.loess import loess as loess_klass
    except ImportError as e:
        msg = "For loess smoothing, install 'scikit-misc'"
        raise PlotnineError(msg) from e

    x, y, weights = _xyw(data)
    kwargs = params["method_args"]

    extrapolate = min(xseq) < min(x) or max(xseq) > max(x)
    if "surface" not in kwargs and extrapolate:
        # Creates a loess model that allows extrapolation
        # when making predictions
        kwargs["surface"] = "direct"
        warnings.warn(
            "Making prediction outside the data range, "
            'setting loess control parameter `surface="direct"`.',
            PlotnineWarning,
        )

    if "span" not in kwargs:
        kwargs["span"] = params["span"]

    lo = loess_klass(x, y, weights, **kwargs)
    lo.fit()

    res = {"x": xseq}

    if params["se"]:
        alpha = 1 - params["level"]
        prediction = lo.predict(xseq, stderror=True)
        ci = prediction.confidence(alpha=alpha)
        res["se"] = prediction.stderr
        res["ymin"] = ci.lower
        res["ymax"] = ci.upper
    else:
        prediction = lo.predict(xseq, stderror=False)

    res["y"] = prediction.values  # noqa: PD011

    return frame.new(res, backend=data.implementation)


def mavg(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit moving average
    """
    method_args = params["method_args"]
    window = method_args["window"]
    if (
        not isinstance(window, (int, np.integer))
        or isinstance(window, bool)
        or window < 0
    ):
        raise ValueError("window must be a non-negative integer")

    x, y, _ = _xyw(data)
    n = len(data)

    mean, std = _rolling_mean_std(y, method_args, params["se"])
    # Match the sampled windows before skipping the first results.
    step = method_args.get("step")
    res: dict[str, FloatArray | FloatSeries] = {
        "x": x[::step][window:],
        "y": mean[window:],
    }

    if std is not None:
        stderr = std[window:]
        dof = n - window
        res["ymin"], res["ymax"] = tdist_ci(
            res["y"], dof, stderr, params["level"]
        )
        res["se"] = stderr

    return frame.new(res, backend=data.implementation)


def _rolling_mean_std(
    y: FloatArray, method_args: dict[str, Any], se: bool
) -> tuple[FloatArray, FloatArray | None]:
    """
    Compute rolling means and optional sample standard deviations

    By default, each window ends at the current observation and
    incomplete windows give NaN. Options beyond `window` require
    pandas. With `se=False`, the second result is `None`.
    """
    if set(method_args) - {"window"}:
        import pandas as pd

        rolling = pd.Series(y).rolling(**method_args)
        mean = rolling.mean().to_numpy()
        std = rolling.std().to_numpy() if se else None
        return mean, std

    window = method_args["window"]
    mean = np.full(len(y), np.nan)
    std = np.full(len(y), np.nan) if se else None
    if not 0 < window <= len(y):
        return mean, std

    windows = np.lib.stride_tricks.sliding_window_view(y, window)
    mean[window - 1 :] = windows.mean(axis=1)
    if std is not None and window > 1:
        # NumPy stores a deviation for every element in every window.
        # Limit that buffer to 2 MiB for float64 or one full window.
        batch_size = max(1, 2**18 // window)
        window_std = std[window - 1 :]
        for start in range(0, len(windows), batch_size):
            batch = slice(start, start + batch_size)
            window_std[batch] = windows[batch].std(axis=1, ddof=1)
    return mean, std


def gpr(
    data: DataFrame, xseq: FloatArrayLike, params: dict[str, Any]
) -> DataFrame:
    """
    Fit gaussian process
    """
    try:
        from sklearn import gaussian_process
    except ImportError as e:
        msg = (
            "To use gaussian process smoothing, "
            "You need to install scikit-learn."
        )
        raise PlotnineError(msg) from e

    kwargs = params["method_args"]
    if not kwargs:
        warnings.warn(
            "See sklearn.gaussian_process.GaussianProcessRegressor "
            "for parameters to pass in as 'method_args'",
            PlotnineWarning,
        )

    regressor = gaussian_process.GaussianProcessRegressor(**kwargs)
    x, y, _ = _xyw(data)
    X = np.atleast_2d(x).T
    n = len(data)
    Xseq = np.atleast_2d(xseq).T
    regressor.fit(X, y)

    res = {"x": xseq}
    if params["se"]:
        y, stderr = regressor.predict(Xseq, return_std=True)
        res["y"] = y
        res["se"] = cast("FloatArray", stderr)
        res["ymin"], res["ymax"] = tdist_ci(
            y, n - 1, res["se"], params["level"]
        )
    else:
        res["y"] = cast(
            "FloatArray", regressor.predict(Xseq, return_std=False)
        )

    return frame.new(res, backend=data.implementation)


def tdist_ci(
    x: FloatArray | FloatSeries,
    dof: float | None,
    stderr: FloatArray | FloatSeries,
    level: float,
) -> tuple[FloatArray | FloatSeries, FloatArray | FloatSeries]:
    """
    Confidence Intervals using the t-distribution
    """
    import scipy.stats as stats

    q = (1 + level) / 2
    if dof is None:
        delta = stats.norm.ppf(q) * stderr
    else:
        delta = stats.t.ppf(q, dof) * stderr
    return x - delta, x + delta


def _mean_se(X: FloatArray, covariance: FloatArray) -> FloatArray:
    """Calculate the standard error of the fitted mean at each design point"""
    return np.sqrt(np.sum((X @ covariance) * X, axis=1))


def separate_method_kwargs(
    method_args: Mapping[str, Any],
    init_method: Callable[..., Any],
    fit_method: Callable[..., Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Categorise kwargs passed to the stat

    Some args are of the init method others for the fit method
    The separation is done by introspecting the init & fit methods
    """
    # inspect the methods
    init_kwargs = get_valid_kwargs(init_method, method_args)
    fit_kwargs = get_valid_kwargs(fit_method, method_args)

    # Warn about unknown kwargs
    known_kwargs = set(init_kwargs) | set(fit_kwargs)
    unknown_kwargs = set(method_args) - known_kwargs
    if unknown_kwargs:
        raise PlotnineError(
            "The following method arguments could not be recognised: "
            f"{list(unknown_kwargs)}"
        )
    return init_kwargs, fit_kwargs


def _glm_family(family: str) -> sm.families.Family:
    """
    Get glm-family instance

    Ref: https://www.statsmodels.org/stable/glm.html#families
    """
    import statsmodels.api as sm

    lookup: dict[str, type[sm.families.Family]] = {
        "binomial": sm.families.Binomial,
        "gamma": sm.families.Gamma,
        "gaussian": sm.families.Gaussian,
        "inverseGaussian": sm.families.InverseGaussian,
        "negativeBinomial": sm.families.NegativeBinomial,
        "poisson": sm.families.Poisson,
        "tweedie": sm.families.Tweedie,
    }
    try:
        return lookup[family.lower()](link=None)  # pyright: ignore
    except KeyError as err:
        msg = f"GLM family should be one of {tuple(lookup)}"
        raise ValueError(msg) from err


def _import_statsmodels(method: str, condition: str = "") -> Any:
    """
    Import statsmodels.api, with a helpful error if it is missing
    """
    try:
        import statsmodels.api as sm
    except ImportError as err:
        what = f"'{method}' {condition}".strip()
        msg = (
            f"Smoothing method {what} requires statsmodels "
            "(which requires pandas). Install 'plotnine[statsmodels]' "
            "or use another method."
        )
        raise PlotnineError(msg) from err
    return sm
