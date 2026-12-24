"""Offline unit tests for refactored stock_assistant.py thin CLI."""

from __future__ import annotations

import builtins
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_lab.cache import OHLCVCache
from stock_lab.data_loader import MarketDataLoader
from stock_lab.exceptions import MarketDataNotFoundError
from stock_lab.service import StockLabService


def _make_cli_service(tmp_path: Path) -> StockLabService:
    dates = pd.bdate_range("2025-01-01", periods=80)
    rng = np.random.default_rng(3)

    def build_df(base: float, slope: float) -> pd.DataFrame:
        closes = [base + i * slope + float(rng.normal(0.0, 0.4)) for i in range(80)]
        idx = dates.copy()
        idx.name = "Date"
        return pd.DataFrame(
            {
                "Open": [c - 0.3 for c in closes],
                "High": [c + 1.0 for c in closes],
                "Low": [c - 1.0 for c in closes],
                "Close": closes,
                "Volume": [8000.0] * 80,
            },
            index=idx,
        )

    store = {
        "TCS.NS": build_df(3500.0, 2.5),
        "^NSEI": build_df(23000.0, 10.0),
    }

    def fake_dl(symbol: str, period: str, auto_adjust: bool, progress: bool) -> pd.DataFrame:
        if symbol not in store:
            raise MarketDataNotFoundError(f"Not found: {symbol}")
        return store[symbol]

    return StockLabService(
        loader=MarketDataLoader(
            cache=OHLCVCache(cache_dir=tmp_path, ttl_minutes=60),
            downloader=fake_dl,
        )
    )


def test_importing_stock_assistant_does_not_block(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_input(*args: object, **kwargs: object) -> str:
        raise AssertionError("input() must not run on import")

    monkeypatch.setattr(builtins, "input", fail_input)
    import stock_assistant

    assert hasattr(stock_assistant, "main")


def test_cli_help_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, "stock_assistant.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--ticker" in proc.stdout
    assert "--save-plot" in proc.stdout


def test_cli_json_output_and_headless_plot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import stock_assistant

    svc = _make_cli_service(tmp_path)
    code_json = stock_assistant.main(
        ["--ticker", "TCS", "--timeframe", "6mo", "--json"],
        service=svc,
    )
    assert code_json == 0
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["ticker"]["symbol"] == "TCS.NS"
    assert "signal" in parsed

    plot_file = tmp_path / "charts" / "tcs_bt.png"
    code_bt = stock_assistant.main(
        [
            "--ticker",
            "TCS",
            "--timeframe",
            "6mo",
            "--backtest",
            "--save-plot",
            str(plot_file),
        ],
        service=svc,
    )
    assert code_bt == 0
    assert plot_file.is_file()
    assert plot_file.stat().st_size > 1024
    human_out = capsys.readouterr().out
    assert "Backtest Summary" in human_out
    assert "Disclaimer:" in human_out


def test_cli_exit_codes_for_invalid_and_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import stock_assistant

    svc = _make_cli_service(tmp_path)

    # Invalid ticker -> exit code 2
    assert stock_assistant.main(["--ticker", "TCS.NS.NS"], service=svc) == 2
    assert "Error:" in capsys.readouterr().err

    # Missing data -> exit code 1
    assert stock_assistant.main(["--ticker", "NOPE"], service=svc) == 1
    assert "Error:" in capsys.readouterr().err
