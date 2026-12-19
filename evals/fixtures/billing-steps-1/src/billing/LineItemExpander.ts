// LineItemExpander: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { BundleSplitter } from "./BundleSplitter";
export class LineItemExpander {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "LineItemExpander"] };
    if (this.config.eager) return new BundleSplitter(this.config).apply(out);
    return out;
  }
}
