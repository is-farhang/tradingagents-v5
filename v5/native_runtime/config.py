from pathlib import Path
from copy import deepcopy
from tradingagents.default_config import DEFAULT_CONFIG
ROOT=Path(__file__).resolve().parent
CONFIG=deepcopy(DEFAULT_CONFIG)
CONFIG.update({'llm_provider':'ollama','deep_think_llm':'ta-qwen3-cloud:latest','quick_think_llm':'ta-qwen3-cloud:latest','backend_url':'http://127.0.0.1:11434/v1','results_dir':str(ROOT/'results'),'data_cache_dir':str(ROOT/'cache'),'memory_log_path':str(ROOT/'memory/memory.jsonl'),'checkpoint_enabled':False})
