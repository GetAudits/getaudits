/**
 * The checks behind the rules the service sends (services/shared/.../passwords.py), so each ticks
 * off while the person types. The server checks again; a rule this page does not know stays open.
 */
const CHECKS: Record<string, (password: string) => boolean> = {
  length: (p) => p.length >= 8 && p.length <= 256,
  lower: (p) => /[a-z]/.test(p),
  upper: (p) => /[A-Z]/.test(p),
  number: (p) => /[0-9]/.test(p),
  symbol: (p) => /[\^$*.[\]{}()?"!@#%&/\\,><':;|_~`=+-]/.test(p),
};

export const ruleMet = (code: string, password: string): boolean => CHECKS[code]?.(password) ?? false;
