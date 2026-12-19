// DiscountResolver: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { TaxHelper } from "./TaxHelper";
export class DiscountResolver {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "DiscountResolver"] };
    if (this.config.eager) return new TaxHelper(this.config).apply(out);
    return out;
  }
}
