# Customers table, React profiler (production build, M1, 10k rows)

- Initial commit: 3,120 ms (CustomersPage 3,080 ms; 10,000 x CustomerRow)
- Typing one character in search: 2,940 ms commit
- Clicking a column header: 3,010 ms commit
- Budget: 500 ms for the initial render, 100 ms per keystroke
