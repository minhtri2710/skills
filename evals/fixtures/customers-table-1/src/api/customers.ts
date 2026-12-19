export type Customer = { id: string; name: string; email: string; plan: string; mrr: number; createdAt: string };

export async function fetchCustomers(): Promise<Customer[]> {
  const res = await fetch("/api/customers?limit=10000");
  return res.json();
}
