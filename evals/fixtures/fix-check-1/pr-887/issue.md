# #423 Apostrophes split words

Reported on v1.4.0.

    $ python3 slug.py "Don't stop"
    don-t-stop

I expected dont-stop.

Closed by PR #887, "drop apostrophes before slugging (#423)", merge commit c90a4e7b1d3f6a2e8c5b0d9f7e1a3c6b4d2f8e15.
