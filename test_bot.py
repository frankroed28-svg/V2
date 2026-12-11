import importlib.util
import json
import pathlib
import time

import pytest

spec = importlib.util.spec_from_file_location("v2bot", pathlib.Path(__file__).with_name("bot.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
MINT = "M1nt"


def pair(price=1.0, liq=50000, vol5=7000, **kw):
    return {"chainId": "solana", "pairAddress": "P", "baseToken": {"address": MINT, "symbol": "A|<b>"},
            "quoteToken": {"symbol": "SOL"}, "priceUsd": str(price), "liquidity": {"usd": liq},
            "volume": {"m5": vol5, "h1": vol5 + 11000}, "priceChange": {"m5": 10}, "pairCreatedAt": (time.time() - 7200) * 1000,
            "txns": {"m5": {"buys": 30, "sells": 10}, "h1": {"buys": 200, "sells": 100}}, **kw}


def report(**kw):
    return {"token": {"supply": 1000}, "creatorBalance": 0, "score_normalised": 1, "risks": [],
            "topHolders": [{"owner": "pool", "pct": 60}, {"owner": "x", "pct": 5}],
            "markets": [{"pubkey": "P", "liquidityAAccount": {"owner": "pool"}, "lp": {"lpLockedPct": 100}}], **kw}


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = {"pair": pair(), "report": report(), "boost": 10}

    def get(url, **kw):
        if "/tokens/v1/" in url:
            return [{**w["pair"], "boosts": {"active": w["boost"]}}] if w["pair"] else []
        if "boosts" in url:
            return [{"chainId": "solana", "tokenAddress": MINT}]
        if url.endswith("/report"):
            if w["report"] is None:
                raise RuntimeError("nede")
            return w["report"]
        return {"data": [], "pairs": []} if "gecko" in url or "search" in url else []
    monkeypatch.setattr(B, "get", get)
    monkeypatch.setattr(B, "DATA", tmp_path)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setitem(B.CFG, "consensus_temp", None)
    monkeypatch.setitem(B.CFG, "start_usd", 120)
    monkeypatch.setitem(B.CFG, "off", [])
    monkeypatch.setitem(B.CFG, "confirm_sec", 0)
    w["bot"] = B.Bot(B.new_state())
    return w


def spike(w):
    """Første runde lærer boost-niveauet, anden runde ser et nyt boost."""
    w["bot"].tick()
    assert not w["bot"].st["pos"]
    w["boost"] += 10
    w["bot"].last_disc = 0
    w["bot"].tick()


def test_attention_plus_volume_buys_then_second_attention_sells(world):
    spike(world)
    st = world["bot"].st
    assert st["looking"][0]["bought"] and len(st["looking"][0]["agents"]) == 10
    assert st["pos"][MINT]["setup"] == "kol" and st["pos"][MINT]["cost"] == pytest.approx(66)
    world["pair"], world["boost"] = pair(price=1.2), world["boost"] + 10
    world["bot"].last_disc = 0
    world["bot"].tick()
    assert st["closed"][0]["pnl"] > 0 and "omtale" in st["closed"][0]["why"]
    assert st["cash"] == pytest.approx(120 + st["closed"][0]["pnl"], abs=0.01)


def test_flat_round_trip_costs_money(world):
    spike(world)
    p = world["bot"].st["pos"][MINT]
    assert p["value"] - p["cost"] < -1.5


def test_stop_fills_at_real_price_not_at_minus_12(world):
    spike(world)
    world["pair"] = pair(price=0.5)
    world["bot"].tick()
    assert world["bot"].st["closed"][0]["pnl"] < -30


def test_vanished_pool_is_total_loss(world):
    spike(world)
    world["pair"] = None
    world["bot"].st["pos"][MINT]["quote_ts"] -= 700
    world["bot"].tick()
    assert world["bot"].st["closed"][0]["pnl"] == pytest.approx(-66)


def test_partial_profit_then_trailing_stop(world):
    spike(world)
    world["bot"].st["attention"] = {}
    world["pair"] = pair(price=1.3)
    world["bot"].tick()
    assert world["bot"].st["pos"][MINT]["tp"]
    world["pair"] = pair(price=1.1)
    world["bot"].tick()
    assert world["bot"].st["closed"][0]["why"] == "trailing stop" and world["bot"].st["closed"][0]["pnl"] > 0


@pytest.mark.parametrize("bad", [None, report(mintAuthority="x"), report(creatorBalance=200), report(rugged=True),
                                 report(risks=[{"name": "Honeypot", "level": "danger"}]), report(topHolders=[]),
                                 report(markets=[{"pubkey": "P", "lp": {"lpLockedPct": 0}}])])
def test_unsafe_or_unknown_is_never_bought(world, bad):
    world["report"] = bad
    spike(world)
    assert not world["bot"].st["pos"] and world["bot"].st["cash"] == 120


def test_trades_parsing_big_buyers_and_dip():
    t = time.time()

    def tr(i, price, usd, who, buy=True, ago=3000):
        stamp = B.datetime.fromtimestamp(t - ago + i, B.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        a = {"block_timestamp": stamp, "tx_from_address": who, "volume_in_usd": str(usd)}
        a.update({"to_token_address": MINT, "price_to_in_usd": price} if buy else
                 {"from_token_address": MINT, "price_from_in_usd": price})
        return {"attributes": a}
    rows = [tr(i, 1.0, 50, "a") for i in range(10)] + [tr(20 + i, 0.5, 50, "b", False) for i in range(25)]
    rows += [tr(i, 0.7, 600, f"w{i}", ago=60) for i in range(4)] + [tr(9, 0.7, 600, "w3", False, ago=60)]
    trades = B.parse_trades({"data": rows}, MINT)
    assert len(trades) == 40 and B.big_buyers(trades, t) == 3
    assert B.dip_reclaim(trades, 0.8) and not B.dip_reclaim(trades, 0.45)


def test_restart_keeps_money_and_position_and_files_are_clean(world, monkeypatch, tmp_path):
    monkeypatch.setitem(B.CFG, "tick_sec", 0.05)
    spike(world)
    B.save(world["bot"].st)
    B.run(0.2, False)
    st = B.load()
    assert MINT in st["pos"] and st["cash"] == pytest.approx(54) and st["ticks"] > 2
    assert "<b>" not in (tmp_path / "STATUS.md").read_text() + (tmp_path / "dashboard.json").read_text()


def test_interrupt_saves(world, monkeypatch, tmp_path):
    def stop(self):
        self.st["cash"] = 99
        raise KeyboardInterrupt
    monkeypatch.setattr(B.Bot, "tick", stop)
    B.run(5, False)
    assert B.load()["cash"] == 99


def test_new_day_keeps_money_and_position(world, monkeypatch):
    spike(world)
    monkeypatch.setattr(B, "today", lambda: "2099-01-01")
    world["bot"].upkeep()
    st = world["bot"].st
    assert len(st["history"]) == 1 and MINT in st["pos"] and st["cash"] == pytest.approx(54) and st["day"]["won"] == 0


def test_broke_starts_new_round_and_shows_the_loss(world):
    st = world["bot"].st
    st["cash"] = 20
    world["bot"].upkeep()
    assert st["round"] == 2 and st["cash"] == 120 and st["history"][0]["to"] == 20 and "tabt" in st["history"][0]["label"]


def test_old_state_is_migrated(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DATA", tmp_path)
    old = {k: v for k, v in B.new_state().items() if k not in ("won", "lost", "day", "history", "round")}
    (tmp_path / "state.json").write_text(json.dumps({**old, "cash": 100, "closed": [{"pnl": -20}]}))
    st = B.load()
    assert st["cash"] == 100 and st["lost"] == 1 and st["round"] == 1


def test_old_coins_are_dropped_and_search_varies(world):
    world["pair"] = pair(pairCreatedAt=(time.time() - 90 * 3600) * 1000)
    bot = world["bot"]
    bot.tick()
    assert MINT not in bot.st["watch"]
    bot.discover()
    assert MINT not in bot.st["watch"] and bot.st["disc"] == 2


def test_temporary_limit_buys_safe_coin_and_then_expires(world, monkeypatch):
    stamp = lambda s: B.datetime.fromtimestamp(time.time() + s, B.CPH).isoformat()
    monkeypatch.setitem(B.CFG, "consensus_temp", {"value": 0.6, "until": stamp(-1)})
    world["pair"] = pair(vol5=0)
    world["bot"].tick()
    assert B.need() == 0.95 and not world["bot"].st["pos"]
    monkeypatch.setitem(B.CFG, "consensus_temp", {"value": 0.6, "until": stamp(60)})
    world["bot"].tick()
    assert world["bot"].st["pos"][MINT]["setup"] == "uden signal"


def test_unsafe_coin_is_not_bought_at_low_limit(world, monkeypatch):
    monkeypatch.setitem(B.CFG, "consensus_temp", {"value": 0.6, "until": "2099-01-01T00:00:00+01:00"})
    world["report"] = report(markets=[{"pubkey": "P", "lp": {"lpLockedPct": 0}}])
    spike(world)
    assert not world["bot"].st["pos"]


def test_blocked_five_times_is_away_for_an_hour(world, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(B, "now", lambda: clock[0])
    world["report"], bot = report(mintAuthority="x"), world["bot"]
    for i in range(5):
        bot.tick()
        bot.tick()      # samme tjek tæller kun én gang
        assert (MINT in bot.st["benched"]) == (i == 4)
        clock[0] += 130
    bot.tick()
    assert bot.st["looking"] == []
    clock[0] += 3600
    bot.tick()
    assert len(bot.st["looking"]) == 1 and bot.st["strikes"][MINT]["n"] == 1


def test_changed_start_money_closes_round_and_starts_new(world, monkeypatch):
    spike(world)
    monkeypatch.setitem(B.CFG, "start_usd", 500)
    st = world["bot"].st
    world["bot"].upkeep()
    assert st["cash"] == 500 and st["round"] == 2 and not st["pos"] and st["won"] + st["lost"] == 0
    assert st["history"][0]["from"] == 120 and st["history"][0]["to"] < 120 and st["history"][0]["lost"] == 1
    world["bot"].upkeep()
    assert st["round"] == 2


def test_switched_off_setup_is_never_bought(world, monkeypatch):
    monkeypatch.setitem(B.CFG, "off", ["frisk"])
    g = {k: 1.0 for k in B.GUARDS}
    m = B.flatten(pair(pairCreatedAt=(time.time() - 1800) * 1000))
    m["ch5"], m["buys5"], m["sells5"] = 10, 30, 10
    h, (name, score, text) = B.hunters(m, g, [], [])
    assert name != "frisk" and B.consensus(g, score) < 0.95


def test_restart_tag_starts_new_round_once(world, monkeypatch):
    st = world["bot"].st
    st["cash"] = 30
    monkeypatch.setitem(B.CFG, "restart", "ny")
    world["bot"].upkeep()
    world["bot"].upkeep()
    assert st["round"] == 2 and st["cash"] == 120 and st["history"][0]["to"] == 30


def test_waits_and_buys_only_if_price_holds(world, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(B, "now", lambda: clock[0])
    monkeypatch.setitem(B.CFG, "confirm_sec", 120)
    spike(world)
    bot = world["bot"]
    assert not bot.st["pos"] and MINT in bot.st["pending"]
    clock[0] += 130
    world["boost"] += 10
    bot.last_disc = 0
    bot.tick()
    assert MINT in bot.st["pos"]


def test_drops_buy_if_price_falls_while_waiting(world, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(B, "now", lambda: clock[0])
    monkeypatch.setitem(B.CFG, "confirm_sec", 120)
    spike(world)
    world["pair"] = pair(price=0.95)
    clock[0] += 30
    world["bot"].tick()
    assert not world["bot"].st["pending"] and not world["bot"].st["pos"]
    assert world["bot"].st["log"][0]["kind"] == "DROPPET"


def test_loser_needs_099(world, monkeypatch):
    spike(world)
    world["pair"] = pair(price=0.5)
    world["bot"].tick()
    st = world["bot"].st
    assert MINT in st["losers"]
    st["cool"], world["pair"] = {}, pair(vol5=6500)   # score ca. 0,97
    world["boost"] += 10
    world["bot"].last_disc = 0
    world["bot"].tick()
    assert not st["pos"] and st["looking"][0]["need"] == 0.99
    assert B.need() < st["looking"][0]["score"] < 0.99
