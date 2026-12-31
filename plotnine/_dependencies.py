"""
Availability checks for optional packages without importing them
"""

from importlib.util import find_spec


def is_installed(name: str) -> bool:
    """
    Check whether Python can find an optional package without importing it

    Parameters
    ----------
    name :
        Top-level package name, as used in an import statement.

    Returns
    -------
    :
        `True` if Python can locate the package. A missing or blocked
        package gives `False`.
    """
    try:
        return find_spec(name) is not None
    except (ImportError, ValueError):
        # e.g. sys.modules[name] is None
        return False
