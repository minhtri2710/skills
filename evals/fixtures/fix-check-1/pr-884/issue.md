# #415 Leading and trailing punctuation leaves dashes

Reported on v1.4.0.

    $ python3 slug.py "--Hello, World!--"
    -hello-world-

I expected hello-world.

Closed by PR #884, "trim dashes from slug ends (#415)", merge commit 7b3d9e1f04c6a28b5e7d1c3f9a0b6e2d4c8f1a73.
