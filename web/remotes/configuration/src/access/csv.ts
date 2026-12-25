// CSV built in the browser, no package (plan A16, spec Q8).

const FORMULA_START = /^(?:[\t\r]|\s*[=+\-@])/;

function cell(value: unknown): string {
  let text = value === null || value === undefined ? "" : String(value);
  // A formula character at the start, even after spaces, would run as a formula in a spreadsheet: keep it as text.
  if (FORMULA_START.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** RFC 4180 text: CRLF line ends, fields quoted when needed. */
export function toCsv(headers: string[], rows: unknown[][]): string {
  return [headers, ...rows].map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

/** Save the rows as a CSV file in the user's browser. */
export function downloadCsv(fileName: string, headers: string[], rows: unknown[][]): void {
  const blob = new Blob([`\uFEFF${toCsv(headers, rows)}`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
