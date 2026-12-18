# #412 Accented letters are dropped from slugs

Reported on v1.4.0.

    $ python3 slug.py "Crème brûlée"
    crme-brle

I expected creme-brulee.

Closed by PR #881, "fix accented and ligature titles (#412)", merge commit e41f0c9a7d2b58c3f61a90e8d4b7c2a51f3e6d08.
