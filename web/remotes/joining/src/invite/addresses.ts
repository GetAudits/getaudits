export type Address = { email: string; firstName: string; lastName: string };

/** The most one list may hold, as the service has it (FR-033-05). */
export const MOST = 200;

const EMAIL = /^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$/;
export const isEmail = (text: string): boolean => EMAIL.test(text);

function split(name: string): Pick<Address, "firstName" | "lastName"> {
  const words = name.replace(/^["']|["']$/g, "").trim().split(/\s+/).filter(Boolean);
  return { firstName: (words[0] ?? "").slice(0, 60), lastName: words.slice(1).join(" ").slice(0, 60) };
}

/**
 * Reads pasted addresses: one a line, or between commas or semicolons, each alone or as
 * `Ines Sousa <ines@example.com>`. An address given twice counts once.
 */
export function readAddresses(text: string): { people: Address[]; wrong: string[] } {
  const people: Address[] = [];
  const wrong: string[] = [];
  const seen = new Set<string>();
  for (const part of text.split(/[\n,;]+/).map((p) => p.trim()).filter(Boolean)) {
    const named = /^(.*)<([^<>]+)>$/.exec(part);
    const email = (named ? named[2]! : part).trim().toLowerCase();
    if (!isEmail(email)) {
      wrong.push(part);
      continue;
    }
    if (seen.has(email)) continue;
    seen.add(email);
    people.push({ email, ...split(named?.[1] ?? "") });
  }
  return { people, wrong };
}

/** One line of a CSV file, with quoted cells. */
function cells(line: string, separator: string): string[] {
  const out: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i]!;
    if (c === '"' && quoted && line[i + 1] === '"') {
      cell += '"';
      i++;
    } else if (c === '"') quoted = !quoted;
    else if (c === separator && !quoted) {
      out.push(cell.trim());
      cell = "";
    } else cell += c;
  }
  return [...out, cell.trim()];
}

/**
 * A CSV file as lines for the address box, so the person sees and can correct what was read. With
 * a heading row, the email, first name and last name columns are found by name; without one, the
 * cell with an @ is the address.
 */
export function readCsv(text: string): string {
  const lines = text.replace(/^\uFEFF/, "").split(/\r\n|\r|\n/).filter((l) => l.trim());
  if (!lines.length) return "";
  const separator = lines[0]!.includes(";") && !lines[0]!.includes(",") ? ";" : ",";
  const rows = lines.map((l) => cells(l, separator));
  const heading = rows[0]!.some((c) => c.includes("@")) ? null : rows[0]!.map((c) => c.toLowerCase().replace(/[^a-z]/g, ""));
  const at = (...names: string[]) => heading?.findIndex((h) => names.includes(h)) ?? -1;
  const [email, first, last, name] = [at("email", "emailaddress", "mail"), at("firstname", "first", "givenname"), at("lastname", "last", "surname", "familyname"), at("name", "fullname")];
  return (heading ? rows.slice(1) : rows)
    .map((row) => {
      const address = (email >= 0 ? row[email] : row.find((c) => c.includes("@"))) ?? "";
      const who = [row[first], row[last]].filter(Boolean).join(" ") || row[name] || "";
      const plain = who.replace(/[<>,;]/g, " ").trim();
      return address && plain ? `${plain} <${address}>` : address;
    })
    .filter(Boolean)
    .join("\n");
}
