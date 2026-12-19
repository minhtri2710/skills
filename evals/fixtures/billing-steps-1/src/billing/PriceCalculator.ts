// PriceCalculator: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { DiscountResolver } from "./DiscountResolver";
export class PriceCalculator {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "PriceCalculator"] };
    if (this.config.eager) return new DiscountResolver(this.config).apply(out);
    return out;
  }
}
