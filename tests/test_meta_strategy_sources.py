import json

from portfolio.meta_strategy_sources import (
    merge_series,
    parse_fred_series_csv,
    parse_tiingo_adjusted_prices,
)


def test_tiingo_parser_uses_adjusted_close():
    payload = json.dumps(
        [
            {
                "date": "2026-07-24T00:00:00.000Z",
                "close": 600.0,
                "adjClose": 598.25,
            }
        ]
    )

    points = parse_tiingo_adjusted_prices(payload)

    assert points[0].value == 598.25
    assert points[0].as_of_date.isoformat() == "2026-07-24"


def test_fred_parser_accepts_observation_date_and_missing_values():
    payload = "observation_date,WALCL,WDTGAL\n2026-07-22,7000000,.\n2026-07-23,.,500000\n"

    parsed = parse_fred_series_csv(payload)

    assert parsed["WALCL"][0].value == 7000000.0
    assert parsed["WDTGAL"][0].value == 500000.0


def test_current_fred_values_win_when_splicing_archive():
    historical = parse_fred_series_csv(
        "DATE,BAMLH0A0HYM2\n2026-07-20,3.1\n2026-07-21,3.2\n"
    )["BAMLH0A0HYM2"]
    current = parse_fred_series_csv(
        "DATE,BAMLH0A0HYM2\n2026-07-21,3.25\n"
    )["BAMLH0A0HYM2"]

    merged = merge_series(historical, current)

    assert [point.value for point in merged] == [3.1, 3.25]


def test_official_fallback_preserves_bytes_and_rejects_wrong_vintage_or_window():
    from datetime import date, datetime, timezone
    from portfolio.meta_strategy_sources import OfficialMetaStrategySourceClient, MetaStrategyError, RawSource

    now = datetime.now(timezone.utc)
    label = "WALCL_" + now.strftime("%Y%m%d")
    client = OfficialMetaStrategySourceClient(tiingo_token=str(1))
    requests = []

    def read(url, **kwargs):
        requests.append(url)
        if "alfred.stlouisfed.org" not in url:
            raise MetaStrategyError("unavailable")
        return RawSource("", url, data, now)

    client._read = read

    def load():
        return client.fetch_fred_group(
            series_ids=("WALCL",), source_name="fred_liquidity",
            start_date=date(2025, 7, 1), end_date=date(2025, 7, 27),
        )

    data = f"observation_date,{label}\n2025-07-23,1234\n".encode()
    parsed, raw = load()
    assert parsed["WALCL"][0].value == 1234
    assert raw[0].content == data and len(requests) == 2
    assert raw[0].url.endswith("vintage_date=" + now.date().isoformat())
    for header, row in [(label+"0", "2025-07-23,1"), (label, "2025-07-28,1"),
                        (label, "2025-07-23,NaN"), (label, "2025-07-23,1\n2025-07-23,2")]:
        data = f"observation_date,{header}\n{row}\n".encode()
        try:
            load()
        except MetaStrategyError:
            continue
        raise AssertionError("invalid alternative accepted")
