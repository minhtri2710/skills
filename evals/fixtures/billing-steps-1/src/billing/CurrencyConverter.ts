// CurrencyConverter: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { RoundingPolicy } from "./RoundingPolicy";
export class CurrencyConverter {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "CurrencyConverter"] };
    if (this.config.eager) return new RoundingPolicy(this.config).apply(out);
    return out;
  }
}
