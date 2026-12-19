// BundleSplitter: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { CouponValidator } from "./CouponValidator";
export class BundleSplitter {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "BundleSplitter"] };
    if (this.config.eager) return new CouponValidator(this.config).apply(out);
    return out;
  }
}
