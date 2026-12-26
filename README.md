# Casepath

Where do loan applications get stuck, and what should a bank fix first? Casepath answers that from
the bank's own event log: 31,509 real applications and 1.2 million events from a Dutch lender in 2016.

![The process map](docs/images/map.png)

## What it found

- **Most waiting is for the customer.** An approved loan takes 18.1 days on average. 13.8 of those are
  spent waiting for the customer and 3.1 for the bank.
- **23% of applications end in silence.** 7,156 are cancelled on day 30 after the offer, which looks
  like an automatic limit.
- **Asking again for documents is slow.** Approval takes a median of 1.8 days from the first check when
  nothing is missing, and 8.0 days when documents are asked for twice more.
- **Faster checks help, but only a little.** If no document check took over 2 days, the median approved
  loan would take 13.6 days instead of 14.8, at best.
- **Predicting who stays silent mostly does not work.** AUC 0.60 on a later period scored once, where 0.50 is
  guessing. The riskiest fifth were cancelled 50% of the time, against 37% overall.

The recommendation is in the [one-page memo](docs/memo.md).

## Two traps this project avoids

**A leak that looked like success.** The first model scored 0.84. The credit score was the reason: the bank's
system fills it in after an offer is accepted, but stores it on the earlier "offer created" event. Cutting the
log off by time does not catch that. The field is now banned and a test enforces it.

**A comparison that points the wrong way.** 85% of applications asked for more documents are approved, against
28% of the rest. Asking for documents does not help: customers who never reply are never asked. Casepath only
compares applications that reached the same point.

## Run it

You need Python 3.12 or newer and Node 22.

```
python -m venv .venv
.venv/Scripts/activate          # Windows; on Mac or Linux: source .venv/bin/activate
pip install -e ".[dev]"
npm --prefix web ci
npm --prefix web run build
casepath build                  # downloads 30 MB, checks it, and measures the process
casepath app                    # http://127.0.0.1:8200
```

`casepath build --sample` and `casepath app --sample` use a small invented log instead.

## How it works

| Part | What it does |
|---|---|
| `ingest.py` | Checks the download against a checksum and reads the 550 MB file one application at a time |
| `tables.sql` | Turns events into status changes, waits and outcomes in DuckDB |
| `analyse.py` | Flow, waits, the silence curve, checks, follow-up calls and what-if |
| `predict.py` | The early warning, following a [plan written first](docs/evaluation_plan.md) |
| `app.py`, `web/` | FastAPI and a React app |

The process map is worked out here, not by a process mining library. Applications still open when the log
ends are counted correctly instead of dropped (the Aalen-Johansen method). Numbers above come from
[results/](results).

Tests: `pytest`, and `npm --prefix web run test:e2e` for the browser tests, which include accessibility checks.

## Limits

- One bank, one country, one year. The 30-day limit and the meaning of each status are read from the data;
  the bank's rules are not public.
- Links are not causes. Customers called again were cancelled about as often as those who were not, but nobody
  chose at random who to call.
- "What if" assumes customers act the same when the bank is faster. Read it as the most you could gain.
- Waits are in calendar days, so weekends count.
- The model's risk estimates run a little high in the final period.

## Data

van Dongen, B. (2017). *BPI Challenge 2017*. Version 1. 4TU.ResearchData.
https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b

The data is for non-commercial use with credit, under the 4TU General Terms of Use. It is not in this repository.
