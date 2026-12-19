// CartNormalizer: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { TotalsAssembler } from "./TotalsAssembler";
export class CartNormalizer {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "CartNormalizer"] };
    if (this.config.eager) return new TotalsAssembler(this.config).apply(out);
    return out;
  }
}
