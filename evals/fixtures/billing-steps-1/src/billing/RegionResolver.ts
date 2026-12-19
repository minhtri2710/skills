// RegionResolver: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { PriceCache } from "./PriceCache";
export class RegionResolver {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "RegionResolver"] };
    if (this.config.eager) return new PriceCache(this.config).apply(out);
    return out;
  }
}
