# Recovery and validation notes

- Original V4 entry source is byte-for-byte preserved (SHA-256 checked).
- Nine runtime modules were recovered by reading literal strings from the V5 restore script without running it.
- The final Colab launcher confirms 13 symbols: XAUUSD, EURUSD, GBPUSD, Wall Street 30, XAGUSD, USDJPY, GBPJPY, EURJPY, AUDUSD, USDCAD, NVDA, TSLA, AAPL. These are the actual final configuration, not a new trading universe.
- Final model: Qwen3 4B Instruct 2507 Q4_K_M through Ollama, alias `ta-qwen3-cloud:latest`; original launcher used 32768 context, 8192 prediction tokens and GPU verification. The portfolio does not download or run this model.
- The final runner changes for 13 instruments and MetaQuotes demo identity were recovered from the notebook. Machine-specific roots and credentials were replaced with local paths and environment variables. The management upgrade's runner hash was refreshed accordingly.
- The original supplementary position manager remains byte-for-byte identical. The SL validator has been hardened to reject malformed, Boolean, nonfinite and negative broker stop-distance data and invalid proposals without raising; its integrity hash and offline regression tests were updated. The separate management upgrade contains the original stricter management prompt.
- MT5 source files come from the final Mac backup, including demo relay, market reader, SL execution worker, execution guard, broker clock, memory and reset adapters. Personal IDs and token reads were replaced; operational modules are gated by default.
- Legacy preview modules are included as historical source; they are not claimed as the final route.
- Account databases, raw market snapshots, trade history, private logs, cutoff records, Mac metadata, older backup archives, actual credentials, and raw Colab output are omitted. The upstream archive and original uploaded files were not modified.
- Integration with MT5/Wine, remote relay endpoints, Ollama and the Google Colab runtime was not tested. The project is an offline-tested portfolio snapshot, not a production-ready or investment-performance verified deployment.
