# TradingAgents V5

Independent customization and integration portfolio by **Amir Mohammad Farhangian** (Dubai, UAE).

A Python-based, multi-symbol AI trading-agent research project that adapts the original TradingAgents framework for a MetaTrader 5 **demo** environment. The source is recovered from the supplied original strategy, V5 upgrades, final Google Colab configuration and MT5 relay backup.

## Project features

- 13 configured instruments across gold, silver, FX, an equity index and US equities.
- Intraday decision loop using completed M5 and M15 candles, broker quotes and observed demo trade outcomes.
- Local Qwen3 inference through Ollama, using structured JSON entry and position-management decisions.
- ATR-bounded entry risk, broker stop-distance validation, and stop-loss tightening without widening existing risk.
- Separate MT5 demo relay, market reader, portfolio snapshot service, position-management worker, and SQLite execution journal.
- Duplicate/uncertain execution safeguards and historical-outcome memory integration.

## Architecture

```
Market reader / read-only positions (MT5)
              |
       V5 analysis runner + Qwen3 (Ollama)
              |
       Entry and SL validation
              |
       Demo relay / MT5 workers / execution journal
```

| Directory | Purpose |
|---|---|
| `v5/` | Original entry strategy and recovered V5 integration, validation and position-management code |
| `mt5/` | Demo-environment relay, workers and history/memory source |
| `vendor/` | Supplied upstream TradingAgents archive and Apache license |
| `tests/` | Offline tests using synthetic market data and mocked model responses |
| `docs/` | Recovery provenance and configuration notes |

## Offline verification

```sh
python run_tests.py
```

No brokerage login, actual account, model download, order execution or external API request is necessary for these tests. The tests verify source integrity, configuration, core validation, model response parsing, AST instrumentation and journal guards. The external-runtime code is retained for documentation, with a safety gate; full MT5/Ollama/Colab integration has not been revalidated in this portfolio. No returns, win-rate or profitability claims are made.

## Privacy and attribution

Credentials, real account identifiers, account-specific history, databases, logs and private notebook outputs are excluded. Runtime connection details use environment variables instead of personal IDs or token files. The original TradingAgents dependency is credited separately; the portfolio showcases the owner's custom integration rather than claiming authorship of upstream code.
