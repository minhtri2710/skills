// PriceCache: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { CartNormalizer } from "./CartNormalizer";
export class PriceCache {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "PriceCache"] };
    if (this.config.eager) return new CartNormalizer(this.config).apply(out);
    return out;
  }
}
