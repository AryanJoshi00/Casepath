# Decisions

| Decision | Why | What it costs |
|---|---|---|
| A real bank log, not made-up data | Real mess, such as the credit score leak, is the point | One bank, 2016 |
| Data is downloaded, never committed | Its terms ask for credit and non-commercial use | The first run needs the internet |
| Own flow and wait code, no process mining library | The queries are short, and each number can be explained | No automatic model discovery |
| DuckDB with a 1 GB memory limit | It runs on a laptop with little free memory | None noticed |
| "Being completed" counts as waiting for both sides | The log does not say who was slow | 1.2 days per approved loan are not assigned |
| The first ending counts | One application has two endings | One case |
| Calendar days, not working days | Customers wait through weekends too | Checks look slower than staff would feel |
| Predict 7 days after the offer | Early enough to act before day 30 | Less is known than on day 14 |
| Gradient-boosted trees | Best in the choosing period by more than the 0.002 set in advance | Harder to explain than a table of rates |
| Final period scored once | Looking again would make the score too kind | No second try |
| No sign-in | It runs on one laptop | Not ready to be hosted for a team |
