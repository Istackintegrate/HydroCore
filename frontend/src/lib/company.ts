/** Tells the top bar to re-read the company (for example after a new logo is saved). */
export const COMPANY_EVENT = "stokvia:company";
export function notifyCompanyChanged() {
  window.dispatchEvent(new Event(COMPANY_EVENT));
}
