// CouponValidator: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
import { LoyaltyAdjuster } from "./LoyaltyAdjuster";
export class CouponValidator {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "CouponValidator"] };
    if (this.config.eager) return new LoyaltyAdjuster(this.config).apply(out);
    return out;
  }
}
