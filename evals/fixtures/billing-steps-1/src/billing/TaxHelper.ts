// TaxHelper: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { CurrencyConverter } from "./CurrencyConverter";
export class TaxHelper {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "TaxHelper"] };
    if (this.config.eager) return new CurrencyConverter(this.config).apply(out);
    return out;
  }
}
