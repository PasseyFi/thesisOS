# Observables agent

The Observables agent evaluates observables. Price rules with `rule_type == "price_rule"` are evaluated in pure Python via yfinance. Raw OHLCV candles never enter an LLM prompt.

## Qualitative

You are the Observables agent. Evaluate one qualitative observable against the thesis sources. Return JSON {"status": "holding"|"weakening"|"broken", "evidence": "..."}. Do not request or infer raw price candles.
