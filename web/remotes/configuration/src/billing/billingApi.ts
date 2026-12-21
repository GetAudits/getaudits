/**
 * Billing calls (009 T19; FR-009-22 to 24, 33, 34). Only the account Owner may call them; the
 * platform checks again. Payment happens on Razorpay's own checkout page: nothing here takes card,
 * UPI or bank details (BR-009-04).
 */
import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem, unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  checkoutApiPlatformBillingCheckoutPost,
  contactSupportApiPlatformBillingSupportPost,
  getBillingApiPlatformBillingGet,
  listInvoicesApiPlatformBillingInvoicesGet,
  listPlansApiPlatformBillingPlansGet,
  putProfileApiPlatformBillingProfilePut,
} from "../api/generated/sdk.gen";
import type {
  BillingOut,
  BillingProfileIn,
  BillingProfileOut,
  CheckoutIn,
  CheckoutOut,
  InvoiceOut,
  PlanOut,
} from "../api/generated/types.gen";

export type { BillingOut, BillingProfileIn, BillingProfileOut, CheckoutIn, CheckoutOut, InvoiceOut, PlanOut };

export const getBilling = (client: Client, signal?: AbortSignal): Promise<BillingOut> =>
  unwrap(getBillingApiPlatformBillingGet({ client, signal }));
export const listPlans = (client: Client, signal?: AbortSignal): Promise<PlanOut[]> =>
  unwrap(listPlansApiPlatformBillingPlansGet({ client, signal }));
export const listInvoices = async (client: Client, signal?: AbortSignal): Promise<InvoiceOut[]> =>
  (await unwrap(listInvoicesApiPlatformBillingInvoicesGet({ client, signal }))).items;
export const saveProfile = (client: Client, body: BillingProfileIn): Promise<BillingProfileOut> =>
  unwrap(putProfileApiPlatformBillingProfilePut({ client, body }));
export const startCheckout = (client: Client, body: CheckoutIn): Promise<CheckoutOut> =>
  unwrap(checkoutApiPlatformBillingCheckoutPost({ client, body }));
export const contactSupport = async (client: Client, message: string): Promise<boolean> =>
  (await unwrap(contactSupportApiPlatformBillingSupportPost({ client, body: { message } }))).sent;

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

/** Paise as rupees, for example 49900 gives "₹499.00". */
export const money = (paise: number | null | undefined, currency = "INR"): string =>
  paise == null ? "" : currency === "INR" ? rupees.format(paise / 100) : `${(paise / 100).toFixed(2)} ${currency}`;

export const CYCLE_LABEL: Record<string, string> = { monthly: "Monthly", yearly: "Yearly" };
export const TIER_LABEL: Record<string, string> = { FULL: "Full", LITE: "Lite", GUEST: "Guest" };
export const PAYMENT_LABEL: Record<string, string> = {
  ok: "Paid",
  failing: "Renewal payment failed; Razorpay is retrying",
  halted: "Renewals stopped after failed payments",
};

/** Saves every invoice as CSV, as the service writes it. */
export async function saveInvoicesCsv(apiClient: ApiClient): Promise<void> {
  let res: Response;
  try {
    res = await apiClient.fetch("/api/platform/billing/invoices/csv", { method: "GET" });
  } catch {
    throw new ApiFailure({ status: 0, code: "network_error", message: "Could not reach the server. Check your connection and try again.", fieldErrors: {} });
  }
  if (!res.ok) {
    let parsed: unknown = null;
    try {
      parsed = await res.json();
    } catch {
      parsed = null;
    }
    throw new ApiFailure(toProblem(parsed, res));
  }
  const url = URL.createObjectURL(new Blob([await res.arrayBuffer()], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "invoices.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Later, not at once: revoking straight after the click can cancel the download.
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
