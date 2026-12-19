import { CustomerCard } from "../components/CustomerCard";
import type { Customer } from "../types";
import "./CustomerList.css";

export function CustomerList({ customers }: { customers: Customer[] }) {
  return (
    <section className="customer-list">
      <h2>Customers ({customers.length})</h2>
      <div className="customer-grid">
        {customers.map((c) => (
          <CustomerCard key={c.id} customer={c} />
        ))}
      </div>
    </section>
  );
}
