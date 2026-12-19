import type { Customer } from "../types";

export function CustomerCard({ customer }: { customer: Customer }) {
  const initials = customer.firstName[0] + customer.lastName[0];
  return (
    <div className="customer-card">
      <div className="avatar">{initials}</div>
      <div className="name">{customer.firstName} {customer.lastName}</div>
      <div className="company">{customer.company.name}</div>
      <div className="email">{customer.email}</div>
      <div className="since">Customer since {new Date(customer.since).getFullYear()}</div>
    </div>
  );
}
