import itertools
import random
import string
import warnings
from unittest.mock import patch

import narwhals as nw
import numpy as np
import pandas as pd
import pytest

from plotnine import _frame as frame
from plotnine._utils import (
    _margins,
    add_margins,
    join_keys,
    match,
    ninteraction,
    remove_missing,
    uniquecols,
)
from plotnine.data import load_dataset


def test__margins():
    vars = (("vs", "am"), ("gear",))
    lst = _margins(vars, True)
    assert lst == [
        [],
        ["vs", "am"],
        ["am"],
        ["gear"],
        ["vs", "am", "gear"],
        ["am", "gear"],
    ]

    lst = _margins(vars, False)
    assert lst == []

    lst = _margins(vars, ["vs"])
    assert lst == [[], ["vs", "am"]]

    lst = _margins(vars, ["am"])
    assert lst == [[], ["am"]]

    lst = _margins(vars, ["vs", "am"])
    assert lst == [[], ["vs", "am"], ["am"]]

    lst = _margins(vars, ["gear"])
    assert lst == [[], ["gear"]]


def test_add_margins():
    mtcars = load_dataset("mtcars", backend="pandas")
    data = mtcars.loc[:, ["mpg", "disp", "vs", "am", "gear"]]
    n = len(data)
    all_lst = ["(all)"] * n

    vars = (("vs", "am"), ("gear",))
    datax = add_margins(frame.normalise(data), vars, True).to_native()

    assert datax["vs"].dtype == "category"
    assert datax["am"].dtype == "category"
    assert datax["gear"].dtype == "category"

    # What we expect, where each row is of
    # column length n
    #
    # mpg   disp   vs     am     gear
    # ---   ----   --     --     ----
    # *     *      *      *      *
    # *     *      (all)  (all)  *
    # *     *      *      (all)  *
    # *     *      *      *      (all)
    # *     *      (all)  (all)  (all)
    # *     *      *      (all)  (all)

    assert all(datax.loc[0 : n - 1, "am"] != all_lst)
    assert all(datax.loc[0 : n - 1, "vs"] != all_lst)
    assert all(datax.loc[0 : n - 1, "gear"] != all_lst)

    assert all(datax.loc[n : 2 * n - 1, "vs"] == all_lst)
    assert all(datax.loc[n : 2 * n - 1, "am"] == all_lst)

    assert all(datax.loc[2 * n : 3 * n - 1, "am"] == all_lst)

    assert all(datax.loc[3 * n : 4 * n - 1, "gear"] == all_lst)

    assert all(datax.loc[4 * n : 5 * n - 1, "am"] == all_lst)
    assert all(datax.loc[4 * n : 5 * n - 1, "vs"] == all_lst)
    assert all(datax.loc[4 * n : 5 * n - 1, "gear"] == all_lst)

    assert all(datax.loc[5 * n : 6 * n - 1, "am"] == all_lst)
    assert all(datax.loc[5 * n : 6 * n - 1, "gear"] == all_lst)


def test_ninteraction():
    simple_vectors = [
        list(string.ascii_lowercase),
        random.sample(string.ascii_lowercase, 26),
        list(range(1, 27)),
    ]

    # vector of unique values is equivalent to rank
    for case in simple_vectors:
        data = pd.DataFrame(case)
        rank = data.rank(method="min")
        rank = rank[0].astype(int).tolist()
        rank_data = ninteraction(frame.normalise(data))
        assert rank == rank_data

    # duplicates are numbered sequentially
    # data                    ids
    # [6, 6, 4, 4, 5, 5] -> [3, 3, 1, 1, 2, 2]
    for case in simple_vectors:
        rank = pd.DataFrame(case).rank(method="min")
        rank = rank[0].astype(int).repeat(2).tolist()
        data = pd.DataFrame(np.array(case).repeat(2))
        rank_data = ninteraction(frame.normalise(data))
        assert rank == rank_data

    # grids are correctly ranked
    data = pd.DataFrame(list(itertools.product([1, 2], range(1, 11))))
    df = frame.normalise(data)
    assert ninteraction(df) == list(range(1, len(data) + 1))
    assert ninteraction(df, drop=True) == list(range(1, len(data) + 1))

    # zero length dataframe
    data = pd.DataFrame()
    assert ninteraction(frame.normalise(data)) == []

    # dataframe with single variable
    data = pd.DataFrame({"a": ["a"]})
    assert ninteraction(frame.normalise(data)) == [1]

    data = pd.DataFrame({"a": ["b"]})
    assert ninteraction(frame.normalise(data)) == [1]


def test_multitype_sort_marker_tuples():
    pentagon = (5, 0, 60)
    star = (5, 1, 60)
    house = ((-2, -3), (-2, -1), (0, 0), (2, -1), (2, -3), (-2, -3))
    assert frame.multitype_sort([pentagon, star, house]) == [
        house,
        pentagon,
        star,
    ]
    values = [3, house, "a", 1, pentagon, "b"]
    assert frame.multitype_sort(values) == [1, 3, house, pentagon, "a", "b"]
    assert frame.multitype_sort([(10, 0, 0), pentagon]) == [
        pentagon,
        (10, 0, 0),
    ]


def test_ninteraction_unorderable_elements():
    pentagon = (5, 0, 60)
    house = ((-2, -3), (-2, -1), (0, 0), (2, -1), (2, -3), (-2, -3))
    data = pd.DataFrame({"shape": [pentagon, house, pentagon, house]})
    assert ninteraction(frame.normalise(data)) == [2, 1, 2, 1]


def test_ninteraction_drops_unused_categorical_levels_with_missing():
    data = pd.DataFrame(
        {
            "a": pd.Categorical(
                ["x", "y", None, "x"],
                categories=["x", "unused", "y"],
            )
        }
    )

    assert ninteraction(frame.normalise(data), drop=True) == [1, 2, 3, 1]


def test_ninteraction_categorical_missing_values_get_highest_id():
    data = pd.DataFrame(
        {
            "a": pd.Categorical(
                ["x", "y", None, "x"],
                categories=["x", "unused", "y"],
            )
        }
    )

    assert ninteraction(frame.normalise(data), drop=False) == [1, 3, 4, 1]


def test_ninteraction_datetime_series():
    # When a pandas datetime is converted Numpy datetime, the two
    # no longer compare as equal! This test ensures that case is
    # not happening
    lst = ["2020-01-01", "2020-01-02", "2020-01-03"]
    data1 = pd.DataFrame(
        {
            "x": list("abcaabbcc"),
            "date_list": lst * 3,
        }
    )
    data2 = pd.DataFrame(
        {
            "x": list("abcaabbcc"),
            "date_list": pd.to_datetime(lst * 3),
        }
    )

    assert ninteraction(frame.normalise(data1)) == ninteraction(
        frame.normalise(data2)
    )


def test_join_keys():
    data1 = pd.DataFrame(
        {
            "a": [0, 0, 1, 1, 2, 2],
            "b": [0, 1, 2, 3, 1, 2],
            "c": [0, 1, 2, 3, 4, 5],
        }
    )

    # same array and columns the keys should be the same
    data1 = frame.normalise(data1)
    keys = join_keys(data1, data1, ["a", "b"])
    assert list(keys["x"]) == [1, 2, 3, 4, 5, 6]
    assert list(keys["y"]) == [1, 2, 3, 4, 5, 6]

    # Every other element of data2['b'] is changed
    # so every other key should be different
    data2 = pd.DataFrame(
        {
            "a": [0, 0, 1, 1, 2, 2],
            "b": [0, 11, 2, 33, 1, 22],
            "c": [1, 2, 3, 4, 5, 6],
        }
    )

    keys = join_keys(data1, frame.normalise(data2), ["a", "b"])
    assert list(keys["x"]) == [1, 2, 4, 5, 7, 8]
    assert list(keys["y"]) == [1, 3, 4, 6, 7, 9]


def test_match():
    v1 = [1, 1, 2, 2, 3, 3]
    v2 = [1, 2, 3]
    v3 = [0, 1, 2]
    c = [1]

    assert list(match(v1, v2)) == [0, 0, 1, 1, 2, 2]
    assert list(match(v1, v2, incomparables=c)) == [-1, -1, 1, 1, 2, 2]
    assert list(match(v1, v3)) == [1, 1, 2, 2, -1, -1]

    missing = [None, np.nan, pd.NA]
    assert list(match(missing, [pd.NA, None], start=1)) == [1, 1, 1]
    assert list(match(missing, [np.nan], incomparables=[None])) == [-1] * 3


def test_uniquecols():
    data = pd.DataFrame(
        {
            "x": [1, 2, 3, 4],
            "y": ["a", "b", "c", "d"],
            "z": [8] * 4,
            "other": ["same"] * 4,
        }
    )
    data2 = pd.DataFrame({"z": [8], "other": ["same"]})
    result = uniquecols(frame.normalise(data)).to_native()
    assert result.equals(data2)


@pytest.mark.parametrize("backend", ["pandas", "polars", "pyarrow"])
def test_uniquecols_lists(backend: str) -> None:
    values = {"constant": [[1], [1]], "varying": [[1], [2]]}
    if backend == "polars":
        pl = pytest.importorskip("polars")
        data = pl.DataFrame(
            values, schema_overrides=dict.fromkeys(values, pl.Object)
        )
    elif backend == "pyarrow":
        data = pytest.importorskip("pyarrow").table(values)
    else:
        data = pd.DataFrame(values)

    result = uniquecols(frame.normalise(data))
    assert result.columns == ["constant"]
    assert result["constant"].to_list() == [[1]]


def test_uniquecols_error() -> None:
    error = RuntimeError("cannot count values")
    with (
        patch.object(nw.Series, "n_unique", side_effect=error),
        pytest.raises(RuntimeError) as exc,
    ):
        uniquecols(frame.normalise(pd.DataFrame({"x": [1, 1]})))
    assert exc.value is error


def test_remove_missing():
    data = pd.DataFrame({"a": [1.0, np.nan, 3, np.inf], "b": [1, 2, 3, 4]})

    df = frame.normalise(data)
    with warnings.catch_warnings(record=True) as w:
        res = remove_missing(df, na_rm=True, vars=["b"])
        assert res.to_native().equals(data)

        res = remove_missing(df)
        assert res.rows() == [(1, 1), (3, 3), (np.inf, 4)]

        res = remove_missing(df, na_rm=True, finite=True)
        assert res.rows() == [(1, 1), (3, 3)]
        assert len(w) == 1
