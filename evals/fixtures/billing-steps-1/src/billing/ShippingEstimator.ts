// ShippingEstimator: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { RegionResolver } from "./RegionResolver";
export class ShippingEstimator {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "ShippingEstimator"] };
    if (this.config.eager) return new RegionResolver(this.config).apply(out);
    return out;
  }
}
