/** Mask a WhatsApp number for display (PDPA-friendly): keep the last 4
 * digits, hide the middle, e.g. +65****1234. wa_id stays unmasked in the
 * API as the routing key (02 §P4); the console only masks the render. */
export function maskWaId(waId: string): string {
  const digits = waId.replace(/\D/g, "");
  if (digits.length <= 4) return waId;
  const head = waId.includes("+") ? "+" : "";
  return `${head}****${digits.slice(-4)}`;
}
