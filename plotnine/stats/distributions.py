import scipy.stats as stats

from ..exceptions import PlotnineError

continuous: set[str] = {
    name
    for name in dir(stats)
    if isinstance(getattr(stats, name), stats.rv_continuous)
}
discrete: set[str] = {
    name
    for name in dir(stats)
    if isinstance(getattr(stats, name), stats.rv_discrete)
}
univariate: set[str] = continuous | discrete


def get(name: str) -> stats.rv_continuous | stats.rv_discrete:
    """
    Look up a univariate SciPy distribution

    Parameters
    ----------
    name :
        Distribution name in `scipy.stats`, such as `norm` or `poisson`.

    Raises
    ------
    PlotnineError
        If the name does not identify a univariate distribution.
    """
    if name not in univariate:
        raise PlotnineError(f"Unknown distribution '{name}'")
    return getattr(stats, name)


def get_continuous_distribution(name: str) -> stats.rv_continuous:
    """
    Look up a continuous univariate SciPy distribution

    Parameters
    ----------
    name :
        Distribution name in `scipy.stats`, such as `norm`.

    Raises
    ------
    ValueError
        If the name does not identify a continuous univariate distribution.
    """
    if name not in continuous:
        msg = "Unknown continuous distribution '{}'"
        raise ValueError(msg.format(name))

    return getattr(stats, name)


def get_univariate(name: str) -> stats.rv_continuous | stats.rv_discrete:
    """
    Look up a univariate SciPy distribution

    Parameters
    ----------
    name :
        Distribution name in `scipy.stats`, such as `norm` or `poisson`.

    Raises
    ------
    ValueError
        If the name does not identify a univariate distribution.
    """
    if name not in univariate:
        msg = "Unknown univariate distribution '{}'"
        raise ValueError(msg.format(name))

    return getattr(stats, name)
