// TotalsAssembler: one step of pricing a cart. Callers must call the steps in order (see docs/pricing-order.md).
export class TotalsAssembler {
  constructor(private readonly config: Record<string, unknown> = {}) {}
  apply(cart: any): any {
    const out = { ...cart, steps: [...(cart.steps ?? []), "TotalsAssembler"] };
    return out;
  }
}
