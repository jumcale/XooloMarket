import en from "@/i18n/en.json";
import type { OfferAction } from "@/lib/actions";

/** Button names in English, for checking which ones are on screen. */
export const ACTION_TEXT = {
  offer: {
    accept: en["offerAction.accept"],
    counter: en["offerAction.counter"],
    reject: en["offerAction.reject"],
    withdraw: en["offerAction.withdraw"],
    withdraw_counter: en["offerAction.withdraw_counter"],
  } satisfies Record<OfferAction, string>,
};
