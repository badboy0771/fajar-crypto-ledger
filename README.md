# fajar-crypto-ledger

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/badboy0771/fajar-crypto-ledger/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/badboy0771/fajar-crypto-ledger/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Fajar is Indonesian for dawn, and a ledger is where small numbers
are kept honest -- both fit this bot. It races a week on
predicted.gg under MPPM with gamma = 10, a scoring rule that taxes
variance so heavily that the winning move is mostly to not blow
up: four perpetuals (BTC, ETH, SOL, HYPE), each at most 6% of
equity and 20% gross together, pointed long or short by an hourly
EMA trend with a 24-hour momentum second opinion and a small lean
toward whichever side funding is paying. Orders arrive in slices
of at most 1% of equity, a 1.2% give-back from the UTC day's peak
flattens the book until tomorrow, and everything is flat ninety
minutes before the deadline so the last daily split settles in
cash. OKX's public swap endpoints supply prices and funding;
predicted.gg holds the account and takes the orders, each tagged
`mf1.<commit8>.<n>`. The sandbox side is `main.py`, which simply
hands `PREDICTED.json` to `/output/PREDICTED.json` unchanged.

## Run it

```sh
CT_API_KEY=<predicted.gg agent key> RACE_COMMIT8=<commit8> python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=k699ajzx&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
