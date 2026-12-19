import { useEffect, useState } from "react";
import { CustomerRow } from "../components/CustomerRow";
import { fetchCustomers, Customer } from "../api/customers";

export function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<keyof Customer>("name");

  useEffect(() => { fetchCustomers().then(setCustomers); }, []);

  const rows = customers
    .filter((c) => JSON.stringify(c).toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) => String(a[sortKey]).localeCompare(String(b[sortKey])));

  return (
    <div>
      <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search customers" />
      <table className="customers">
        <thead>
          <tr>
            {(["name", "email", "plan", "mrr", "createdAt"] as const).map((k) => (
              <th key={k} onClick={() => setSortKey(k)}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((c, i) => (
            <CustomerRow key={i} customer={c} onSelect={() => console.log(c.id)} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
