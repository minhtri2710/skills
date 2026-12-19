# Ticket summarizer

Runs every 5 minutes from cron. Each new ticket is summarized and posted to #support-oncall,
where the on-call engineer decides in a few seconds whether to pick it up.

Slack shows only the first 600 characters of a message in the channel; on-call never
opens the rest.
