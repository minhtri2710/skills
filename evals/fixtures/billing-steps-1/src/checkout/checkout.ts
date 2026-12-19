import { CartNormalizer } from "../billing/CartNormalizer";
import { PriceCalculator } from "../billing/PriceCalculator";
import { DiscountResolver } from "../billing/DiscountResolver";
import { TaxHelper } from "../billing/TaxHelper";
import { TotalsAssembler } from "../billing/TotalsAssembler";

export function priceForCheckout(cart: any) {
  let c = new CartNormalizer().apply(cart);
  c = new PriceCalculator().apply(c);
  c = new DiscountResolver().apply(c);
  c = new TaxHelper().apply(c);
  return new TotalsAssembler().apply(c);
}
