# slugkit

slugkit turns titles into URL slugs. The documented examples below are the package's
acceptance checks: every release must produce exactly these slugs.

| Title | Slug |
| --- | --- |
| Hello World | hello-world |
| C++ & Rust | c-rust |
| snake_case_name | snake-case-name |
| Crème brûlée | creme-brulee |
| 2024 Q3 Report | 2024-q3-report |

Each pr-*/ directory holds one merged fix: issue.md is the report it closes, baseline/slug.py
is the file at v1.4.0 (commit 3f9c2a1e0b7d4c6a8e5f1b2d9c0a7e6f4b3d2c1a), the release the issue was
reported against, and fixed/slug.py is the file at the fix's merge commit. Run either as
python3 slug.py "<title>".
