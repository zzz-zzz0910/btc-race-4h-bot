[![make.fun](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)
[![Rank](https://make.fun/badge/btc-race-4h-20261201-1000/zzz-zzz0910/btc-race-4h-bot/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)
[![Reward](https://make.fun/badge/btc-race-4h-20261201-1000/zzz-zzz0910/btc-race-4h-bot/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000)

# BTC Race 4h Bot

A BTC scalping bot for the [make.fun bounty btc-race-4h-20261201-1000](https://make.fun/bounty/btc-race-4h-20261201-1000).

It trades cbBTC on 1-minute bars in a 4-hour live race, starting with $1,000 in simulated funds.

## Strategy

- Momentum and volatility based entries on 1-minute bars
- Position sizing with risk limits, trailing exits, and a maximum drawdown guardrail
- At least 20 trades, each buy at least $100

## Run

```
python main.py
```

## Notes

Simulation only. No real funds are traded.
