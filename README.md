# fajar-crypto-ledger

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/badboy0771/fajar-crypto-ledger/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/badboy0771/fajar-crypto-ledger/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Fajar Crypto Ledger is a steady crypto bot for the predicted.gg
seven-day race, scored by MPPM (gamma = 10) over UTC daily splits.
It trades BTC, ETH, SOL and HYPE perpetuals long or short on an
hourly EMA trend confirmed by 24h momentum, with a small funding
tilt, volatility-scaled sizing (at most 6% of equity per symbol,
20% gross), sliced orders, a 1.2% daily drawdown guard that
flattens and pauses for the rest of the UTC day, and a flatten
ninety minutes before the deadline. Gamma = 10 punishes variance
hard, so the book is deliberately small and slow. Prices and
funding come from OKX's public swap API; orders go to predicted.gg
tagged `mf1.<commit8>.<n>`. `main.py` is the sandbox entrypoint
that copies `PREDICTED.json` to `/output/PREDICTED.json`.

## Run it

```sh
CT_API_KEY=<predicted.gg agent key> RACE_COMMIT8=<commit8> python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=k699ajzx&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
