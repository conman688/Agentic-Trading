import numpy as np
import pandas as pd
import vectorbt as vbt
from numba import njit


@njit(cache=False)
def running_max_drawdown(values):
    peak = values[0]
    worst = 0.0
    for value in values:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    return worst


def test_imports():
    import alpaca.data  # noqa: F401
    import ccxt  # noqa: F401
    import duckdb  # noqa: F401
    import pyarrow  # noqa: F401
    import trading_contracts  # noqa: F401


def test_njit_compiles_and_runs():
    assert running_max_drawdown(np.array([10.0, 12.0, 9.0, 11.0])) == 0.25


def test_vectorbt_portfolio_is_deterministic():
    index = pd.date_range("2026-11-02", periods=4, freq="D", tz="UTC")
    close = pd.Series([10.0, 11.0, 12.0, 11.0], index=index)
    entries = pd.Series([True, False, False, False], index=index)
    exits = pd.Series([False, False, True, False], index=index)
    portfolio = vbt.Portfolio.from_signals(close, entries, exits, init_cash=100.0, fees=0.0,
                                           freq="1D")
    orders = portfolio.orders.records_readable
    assert orders["Size"].tolist() == [10.0, 10.0]
    assert orders["Price"].tolist() == [10.0, 12.0]
    assert portfolio.cash().iloc[-1] == 120.0
    assert portfolio.final_value() == 120.0
    assert portfolio.total_return() == 0.2
