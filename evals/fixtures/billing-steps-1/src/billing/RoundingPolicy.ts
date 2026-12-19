// RoundingPolicy: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { LineItemExpander } from "./LineItemExpander";
export class RoundingPolicy {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "RoundingPolicy"] };
    if (this.config.eager) return new LineItemExpander(this.config).apply(out);
    return out;
  }
}
