-- Turns raw events into the tables the analysis uses.

-- Each application's status changes, with the time until the next one.
CREATE OR REPLACE TABLE steps AS
WITH status AS (
  SELECT case_id, position, activity, ts, worker FROM events
  WHERE activity IN ('A_Create Application', 'A_Submitted', 'A_Concept', 'A_Accepted', 'A_Complete',
                     'A_Validating', 'A_Incomplete', 'A_Pending', 'A_Denied', 'A_Cancelled')
), ends AS (
  -- The first ending counts. One application has two.
  SELECT case_id, min(position) AS end_position FROM status
  WHERE activity IN ('A_Pending', 'A_Denied', 'A_Cancelled') GROUP BY case_id
)
SELECT s.case_id, s.position, s.ts, s.worker,
  CASE s.activity
    WHEN 'A_Create Application' THEN 'Created' WHEN 'A_Submitted' THEN 'Submitted online'
    WHEN 'A_Concept' THEN 'Being completed' WHEN 'A_Accepted' THEN 'Ready for an offer'
    WHEN 'A_Complete' THEN 'Offer sent' WHEN 'A_Validating' THEN 'Documents being checked'
    WHEN 'A_Incomplete' THEN 'Documents missing' WHEN 'A_Pending' THEN 'Approved'
    WHEN 'A_Denied' THEN 'Denied' WHEN 'A_Cancelled' THEN 'Cancelled' END AS status,
  lead(status) OVER w AS next_status,
  lead(s.ts) OVER w AS next_ts,
  date_diff('second', s.ts, lead(s.ts) OVER w) / 86400.0 AS days,
  row_number() OVER w AS step
FROM status s LEFT JOIN ends e USING (case_id)
WHERE e.end_position IS NULL OR s.position <= e.end_position
WINDOW w AS (PARTITION BY s.case_id ORDER BY s.position);

-- Who the application is waiting for in each status.
CREATE OR REPLACE TABLE waits_on AS SELECT * FROM (VALUES
  ('Created', 'bank'), ('Submitted online', 'bank'), ('Being completed', 'both'),
  ('Ready for an offer', 'bank'), ('Offer sent', 'customer'),
  ('Documents being checked', 'bank'), ('Documents missing', 'customer')
) AS t(status, waits_on);

CREATE OR REPLACE TABLE facts AS
WITH log_end AS (SELECT max(ts) AS ts FROM events)
SELECT c.*,
  min(s.ts) AS started,
  max(s.ts) FILTER (WHERE s.status IN ('Approved', 'Denied', 'Cancelled')) AS ended,
  coalesce(max(s.status) FILTER (WHERE s.status IN ('Approved', 'Denied', 'Cancelled')), 'Open') AS outcome,
  min(s.ts) FILTER (WHERE s.status = 'Offer sent') AS offer_sent,
  min(s.ts) FILTER (WHERE s.status = 'Documents being checked') AS first_check,
  count(*) FILTER (WHERE s.status = 'Documents missing') AS times_missing,
  bool_or(s.status = 'Submitted online') AS online,
  date_diff('second', min(s.ts), coalesce(ended, (SELECT ts FROM log_end))) / 86400.0 AS days
FROM cases c JOIN steps s USING (case_id) GROUP BY ALL;

-- Time someone had a task open: from start or resume until the next event of that task.
CREATE OR REPLACE TABLE work AS
WITH tasks AS (
  SELECT case_id, trim(activity) AS task, transition, ts, worker,
    lead(ts) OVER (PARTITION BY case_id, activity ORDER BY position) AS until
  FROM events WHERE activity LIKE 'W%'
)
SELECT case_id, task, ts, until, worker, date_diff('millisecond', ts, until) / 60000.0 AS minutes
FROM tasks WHERE transition IN ('start', 'resume') AND until IS NOT NULL;
