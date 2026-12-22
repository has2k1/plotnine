import inspect
import locale
import os
import shutil
import types
import warnings
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.testing.compare import compare_images

from plotnine import ggplot, theme
from plotnine._mpl import MPL_LT_311
from plotnine.composition import (
    Beside,
    Compose,
    Stack,
    inset_element,
    plot_annotation,
)
from plotnine.options import set_option
from plotnine.themes.theme import DEFAULT_RCPARAMS

TOLERANCE = 2  # Default tolerance for the tests
DPI = 72  # Default DPI for the tests

# To get uniform test images, we use fonts that ship with matplotlib
DEFAULT_RCPARAMS["font.monospace"] = ["Dejavu Sans Mono"]
DEFAULT_RCPARAMS["font.sans-serif"] = ["Dejavu Sans"]
DEFAULT_RCPARAMS["font.serif"] = ["Dejavu Serif"]

# Set figure size and DPI through package options so plot themes can override
# them. Tests that omit either setting retain a 640-by-480-pixel image at
# 72 DPI. Configure the options before test modules construct their themes.
set_option("dpi", DPI)
set_option("figure_size", (640 / DPI, 480 / DPI))

# Give compositions and standalone insets more room than a single plot.
default_composition_theme = theme(figure_size=(8, 6), dpi=DPI)

# The dataframe library that the plots are tested with. The tests
# create pandas dataframes, and with the polars backend the data is
# converted to polars just before it enters a plot. That way, every
# plot in the test suite also tests the polars backend.
BACKEND = os.environ.get("PLOTNINE_TEST_BACKEND", "pandas")
KNOWN_FAILURES_FILE = Path(__file__).parent / "known_failures_polars.txt"


def pytest_addoption(parser):
    parser.addoption(
        "--backend",
        default=None,
        choices=("pandas", "polars"),
        help="Dataframe library to test the plots with.",
    )


def pytest_configure(config):
    global BACKEND
    BACKEND = config.getoption("--backend") or BACKEND
    config.addinivalue_line(
        "markers",
        "pandas_only: the test uses features that only pandas has, "
        "e.g. the index",
    )
    if BACKEND == "polars":
        _use_polars_data()


def pytest_report_header(config):
    return f"plotnine dataframe backend: {BACKEND}"


def _read_known_failures() -> set[str]:
    if not KNOWN_FAILURES_FILE.exists():
        return set()
    lines = KNOWN_FAILURES_FILE.read_text().splitlines()
    return {
        line.split("#")[0].strip()
        for line in lines
        if line.split("#")[0].strip()
    }


def pytest_collection_modifyitems(config, items):
    """
    Mark the tests that are known to fail with polars

    They are marked as strict xfails, so that the list has to be
    updated when a test starts passing. The tests that use features
    that only pandas has are skipped.
    """
    import pytest

    if BACKEND != "polars":
        return

    known = _read_known_failures()
    skip = pytest.mark.skip(reason="The test uses features only pandas has")
    for item in items:
        if item.get_closest_marker("pandas_only"):
            item.add_marker(skip)
        elif item.nodeid in known:
            item.add_marker(
                pytest.mark.xfail(reason="Known polars failure", strict=True)
            )


def pandas_to_polars(data):
    """
    Convert a pandas dataframe to polars, the way a polars user
    would have created it
    """
    import pandas as pd
    import polars as pl
    import pyarrow as pa

    # geopandas dataframes (subclasses) are pandas only
    if type(data) is not pd.DataFrame:
        return data

    columns = {}
    for name, col in data.items():
        name = str(name)
        if isinstance(col.dtype, pd.CategoricalDtype):
            cats = [str(c) for c in col.cat.categories]
            values = [None if pd.isna(v) else str(v) for v in col]
            # A polars Categorical has the categories in lexical order.
            # A custom order requires an Enum, which is ordinal.
            custom_order = cats != sorted(cats)
            if col.cat.ordered or custom_order:
                dtype = pl.Enum(cats)
            else:
                dtype = pl.Categorical
            columns[name] = pl.Series(name, values, dtype=pl.String).cast(
                dtype
            )
        else:
            try:
                columns[name] = pl.from_pandas(col)
            except (pa.ArrowInvalid, TypeError):
                if col.dtype != object:
                    raise
                # Mixed objects can raise a plain TypeError in Polars.
                # Preserve them only if Arrow also rejects the values.
                try:
                    pa.Array.from_pandas(col)
                except (pa.ArrowInvalid, pa.ArrowTypeError):
                    columns[name] = pl.Series(name, list(col), dtype=pl.Object)
                else:
                    raise
    return pl.DataFrame(columns)


def _use_polars_data():
    """
    Convert pandas dataframes to polars as they enter a plot
    """
    from plotnine.layer import GeneratedData, layer

    original = layer._make_layer_data

    def _make_layer_data(self, plot_data):
        if callable(self._data) and not isinstance(self._data, GeneratedData):
            if not getattr(self._data, "_polars_wrapped", False):
                # The test functions are written for pandas
                func = self._data

                def wrapped(data):
                    if hasattr(data, "to_pandas"):
                        data = data.to_pandas()
                    return pandas_to_polars(func(data))

                wrapped._polars_wrapped = True
                self._data = wrapped
        else:
            self._data = pandas_to_polars(self._data)
        return original(self, pandas_to_polars(plot_data))

    layer._make_layer_data = _make_layer_data


tests_dir = Path(__file__).parent
baseline_images_dir = tests_dir / "baseline_images"
result_images_dir = tests_dir / "result_images"

if not baseline_images_dir.exists():
    raise OSError(
        "The baseline image directory does not exist. "
        "This is most likely because the test data is not installed. "
        "You may need to install plotnine from source to get the "
        "test data."
    )

if MPL_LT_311:
    raise OSError(
        "Install Matplotlib>=3.11 to run the tests. The baseline images use "
        "Matplotlib 3.11 text metrics, which differ from those in installed "
        f"Matplotlib {mpl.__version__}. plotnine itself supports "
        "Matplotlib>=3.10."
    )


def raise_no_baseline_image(filename: str):
    raise Exception(f"Baseline image {filename} is missing")


def compare_with_baseline(
    obj: ggplot | Compose | inset_element,
    filenames: types.SimpleNamespace,
) -> bool:
    """
    Compare a saved result image with its baseline image

    Parameters
    ----------
    obj :
        Object the result image was drawn from. It stores the comparison
        error for the pytest error message.
    filenames :
        Result, baseline and expected filenames for the test image.
    """
    if filenames.baseline.exists():
        shutil.copyfile(filenames.baseline, filenames.expected)
    else:
        # Putting the exception in short function makes for
        #  short pytest error messages
        raise_no_baseline_image(filenames.baseline)

    err = compare_images(
        filenames.expected, filenames.result, TOLERANCE, in_decorator=True
    )
    obj._err = err  # pyright: ignore[reportAttributeAccessIssue]
    return not err


def ggplot_equals(plot: ggplot, name: str) -> bool:
    """
    Compare ggplot object to image determined by `right`

    Parameters
    ----------
    plot :
        ggplot object
    name :
        Identifier for the test image

    This function is meant to monkey patch ggplot.__eq__
    so that tests can use the `assert` statement.
    """
    test_file = inspect.stack()[1][1]
    filenames = make_test_image_filenames(name, test_file)
    # Save the figure before testing whether the original image
    # actually exists. This makes creating new tests much easier,
    # as the result image can afterwards just be copied.
    with _test_cleanup():
        plot.save(filenames.result, verbose=False)

    return compare_with_baseline(plot, filenames)


ggplot.__eq__ = ggplot_equals


def draw_test(self):
    """
    Try drawing the ggplot object

    Parameters
    ----------
    self : ggplot
        ggplot object

    This function is meant to monkey patch ggplot.draw_test
    so that tests can draw and not care about cleaning up
    the MPL figure.
    """
    with _test_cleanup():
        self.draw()


ggplot.draw_test = draw_test


def pytest_assertrepr_compare(op, left, right):
    if (
        isinstance(left, (ggplot, Compose))
        and isinstance(right, str)
        and op == "=="
    ):
        msg = (
            "images not close: {actual:s} vs. {expected:s} "
            "(RMS {rms:.2f})".format(**left._err)
        )
        return [msg]


def make_test_image_filenames(name, test_file):
    """
    Create filenames for testing

    Parameters
    ----------
    name : str
        An identifier for the specific test. This will make-up
        part of the filenames.
    test_file : str
        Full path of the test file. This will determine the
        directory structure

    Returns
    -------
    out : types.SimpleNamespace
        Object with 3 attributes to store the generated filenames

            - result
            - baseline
            - expected

        `result`, is the filename for the image generated by the test.
        `baseline`, is the filename for the baseline image to which
        the result will be compared.
        `expected`, is the filename to the copy of the baseline that
        will be stored in the same directory as the result image.
        Creating a copy make comparison easier.
    """
    name = Path(name).with_suffix(".png")
    expected_name = f"{name.stem}-expected{name.suffix}"
    subdir = Path(test_file).stem
    filenames = types.SimpleNamespace(
        baseline=baseline_images_dir / subdir / name,
        result=result_images_dir / subdir / name,
        expected=result_images_dir / subdir / expected_name,
    )
    filenames.result.parent.mkdir(parents=True, exist_ok=True)
    return filenames


class _test_cleanup:
    def __enter__(self):
        # The baseline images are created in this locale, so we should use
        # it during all of the tests.
        try:
            locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
        except locale.Error:
            try:
                locale.setlocale(locale.LC_ALL, "English_United States.1252")
            except locale.Error:
                warnings.warn(
                    "Could not set locale to English/United States. "
                    "Some date-related tests may fail"
                )

        # make sure we don't carry over bad plots from former tests
        plt.close("all")
        n_figs = len(plt.get_fignums())
        msg = (
            f"No. of open figs: {n_figs}. Make sure the "
            "figures from the previous tests are cleaned up."
        )
        assert n_figs == 0, msg

        mpl.use("Agg")
        # These settings *must* be hardcoded for running the comparison
        # tests
        mpl.rcdefaults()  # Start with all defaults
        mpl.rcParams["text.hinting"] = "auto"
        mpl.rcParams["text.antialiased"] = True
        return self

    def __exit__(self, exc_type, exc_value, exc_traceback):
        plt.close("all")
        warnings.resetwarnings()


def composition_equals(cmp: Compose, name: str) -> bool:
    """
    Compare plot composition to image determined by `right`

    Parameters
    ----------
    cmp :
        Plot Composition
    name :
        Identifier for the test image

    This function is meant to monkey patch Compose.__eq__
    so that tests can use the `assert` statement.
    """
    test_file = inspect.stack()[1][1]
    filenames = make_test_image_filenames(name, test_file)

    # Apply the test default after any complete theme broadcast with `&`. Its
    # default figure size is indistinguishable from an explicit choice.
    # Preserve a size set on a partial annotation theme because it explicitly
    # sizes the composition.
    annotation_theme = cmp.annotation.theme
    declares_own_size = (
        not annotation_theme.complete
        and annotation_theme.getp("figure_size") is not None
    )
    composition_theme = (
        default_composition_theme + annotation_theme
        if declares_own_size
        else default_composition_theme
    )

    _cmp = cmp + plot_annotation(theme=composition_theme)

    with _test_cleanup():
        _cmp.save(filenames.result)

    return compare_with_baseline(cmp, filenames)


# Note that, dataclass subclasses have their own __eq__ and not that of the
# parent class.
Compose.__eq__ = composition_equals  # pyright: ignore[reportAttributeAccessIssue]
Beside.__eq__ = composition_equals  # pyright: ignore[reportAttributeAccessIssue]
Stack.__eq__ = composition_equals  # pyright: ignore[reportAttributeAccessIssue]


def inset_element_equals(inset: inset_element, name: str) -> bool:
    """
    Compare standalone-rendered inset_element to its baseline image

    Parameters
    ----------
    inset :
        The inset under test.
    name :
        Identifier for the test image.

    This function is meant to monkey patch inset_element.__eq__ so
    tests can use the `assert` statement. The test theme is applied to
    the implicit blank host (not the inset itself) because
    `figure_size` and `dpi` on an inset's theme are deliberately
    ignored — they belong to the host.
    """
    test_file = inspect.stack()[1][1]
    filenames = make_test_image_filenames(name, test_file)

    host = inset._blank_host + default_composition_theme
    with _test_cleanup():
        (host + inset).save(filenames.result, verbose=False)

    return compare_with_baseline(inset, filenames)


inset_element.__eq__ = inset_element_equals  # pyright: ignore[reportAttributeAccessIssue]


def draw_equals(self: ggplot | Compose, name: str) -> bool:
    """
    Draw the object itself and compare its figure to a baseline image

    Parameters
    ----------
    self :
        Plot or composition to draw.
    name :
        Identifier for the test image.

    This function is meant to monkey patch ggplot.draw_equals and
    Compose.draw_equals. `==` draws a copy, which starts without a
    figure; this draws the object in place, so the image shows what a
    repeat draw of that object produces. The object draws with its own
    theme, so a composition gets the plot test size rather than the
    larger composition test size.
    """
    test_file = inspect.stack()[1][1]
    filenames = make_test_image_filenames(name, test_file)

    with _test_cleanup():
        figure = self.draw()
        with mpl.rc_context(self.theme.rcParams):
            figure.savefig(filenames.result, dpi=figure.get_dpi())

    return compare_with_baseline(self, filenames)


ggplot.draw_equals = draw_equals  # pyright: ignore[reportAttributeAccessIssue]
Compose.draw_equals = draw_equals  # pyright: ignore[reportAttributeAccessIssue]
