// LoyaltyAdjuster: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { ShippingEstimator } from "./ShippingEstimator";
export class LoyaltyAdjuster {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "LoyaltyAdjuster"] };
    if (this.config.eager) return new ShippingEstimator(this.config).apply(out);
    return out;
  }
}
