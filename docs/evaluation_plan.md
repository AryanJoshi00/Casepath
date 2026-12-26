# Evaluation plan

Written after looking at counts and waiting times, and before fitting any model.

**Question.** A week after the offer was sent the customer has still not replied. Will they ever?

- **Who:** applications whose offer was sent, still waiting exactly 7 days later.
- **Known then:** only events up to that moment. A test deletes every later event and checks that no
  input changes.
- **Outcome:** cancelled, against anything else (documents came back, or a decision was made).
- **Unfinished applications** are left out if the log ends before the outcome is known. Every one used has
  at least 45 days of log after its moment, longer than the bank's 30-day limit.
- **Split by time,** using the date of the moment itself: learning before 1 August 2016, choosing the method
  from 15 September to 31 October, final score from 1 November to 17 December. The gap before each period
  is longer than the 30-day limit, so outcomes used for learning were known by then.
- **Methods:** the plain cancellation rate; a table of rates by loan goal and application type; logistic
  regression; gradient-boosted trees.
- **Choice:** lowest log loss in the choosing period. If a simpler method is within 0.002, use the simpler one.
- **Reported:** log loss, Brier score, AUC with a bootstrap range, calibration by tenth, and how many
  cancellations are in the riskiest 20%.
- The final period is scored once, by the chosen method and the plain rate.

**Comparing groups.** Cases are compared only at a shared moment, among those that got that far. Whole-case
comparisons mislead here: customers who never reply can never be asked for missing documents.

## Change made before the final period was scored

The first comparison gave logistic regression an AUC of 0.84 in the choosing period, against 0.58 for
simple group rates. That was too good, and it was a leak. `CreditScore` sits on the "offer created" event,
but it is filled in for 89% of offers that were later accepted and about 0.02% of the others. The bank's
system must have written it back afterwards. `Accepted` and `Selected` on the same event also describe
what happened later.

Ignoring later events does not catch this, because the value is attached to an earlier one. All three
fields are now banned as inputs, and a test enforces it. The methods were then compared again. The final
period had not been looked at.
