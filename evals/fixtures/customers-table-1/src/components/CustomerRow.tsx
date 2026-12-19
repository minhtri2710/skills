import { format, formatDistanceToNow } from "date-fns";
import { Customer } from "../api/customers";

export function CustomerRow({ customer, onSelect }: { customer: Customer; onSelect: () => void }) {
  const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
  return (
    <tr onClick={onSelect}>
      <td>{customer.name}</td>
      <td>{customer.email}</td>
      <td>{customer.plan}</td>
      <td>{money.format(customer.mrr / 100)}</td>
      <td title={format(new Date(customer.createdAt), "PPpp")}>{formatDistanceToNow(new Date(customer.createdAt))} ago</td>
    </tr>
  );
}
