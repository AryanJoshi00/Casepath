# Memo: test a day-10 reminder before speeding up checks

**For:** the head of lending operations. **Decision needed:** approve a six-week trial.

## The problem

Half of approved loans take more than 14.8 days. Most of that time is the customer's: 13.8 of an average
18.1 days. After an offer goes out, 58% of customers reply within two weeks. Few reply after that (69% by day
30), and 7,156 applications, 23% of the year's total, are then closed on day 30.

## What I would do

1. **Trial a different reminder on day 10.** Choose at random which silent customers get it: for example, a
   message saying exactly which documents are needed. Calls alone show no clear link with more replies in this
   data (odds of cancelling 0.92, 95% range 0.79 to 1.06), so do not just call more.
2. **Say up front which documents are needed.** 69% of applications whose documents arrived had something missing
   at least once. Each extra request goes with about three to five more days.
3. **Leave the checking team's size alone for now.** Cutting every check to 2 days would take at most 1.2 days off
   the median.

## How to judge the trial

- **Main measure:** share of customers who reply by day 30.
- **Guardrails:** complaints, refusals after documents arrive, and staff time.
- **Size:** about 40% of customers silent after a week are later cancelled. Detecting a fall from 40% to 36%
  needs about 2,300 customers in each group (80% power, 5% significance).
- **Stop if** complaints rise clearly.

## What I am not sure about

- Some silent customers took a loan elsewhere. A reminder cannot win them back, and the log does not say how many.
- The early-warning model is too weak to choose who gets a reminder. Trial everyone at random first.
- One year from one bank. The process may have changed since 2016.
