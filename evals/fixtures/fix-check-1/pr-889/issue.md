# #419 Slugs over 60 characters are rejected by the CMS

Reported on v1.4.0.

    $ python3 slug.py "Quarterly planning notes for the infrastructure reliability team"
    quarterly-planning-notes-for-the-infrastructure-reliability-team

I expected a slug of at most 60 characters, which the CMS accepts.

Closed by PR #889, "cap slug length (#419)", merge commit 5d8f2a6c3e9b1d7f4a0c8e2b6d3f9a1c7e5b0d42.
