/* "On this page": the jump list, built when the page is built.

   It used to be built in the browser, by a script at the end of the page, so on a slow phone the
   page painted first and the list then pushed the whole article down by its own height. The same list
   is now written into the page here, and the script in layouts/Base.astro only wires up the click.

   The rule is the one the script always had: the page's own `main section > h2` headings; four or
   more of them make a list; a heading with no id gets one made from its text (accents stripped,
   other runs of characters become "-", at most 48 long), and a repeated id gets "-2", "-3".

   onThisPage(html) takes the rendered body of the page (Astro.slots.render("default")) and returns
   { body, toc }: the same html with the missing ids added, and the list's markup ("" when there is
   no list). The text of each entry is in data-t and drawn by styles.css (a::before), not written
   as text: a page's own headings are what a reader's link to a phrase on the page (#:~:text=) and
   check_row_pages.py look for, and a second copy of every heading at the top would be found first.
   If it meets anything it cannot read exactly (an unknown named character reference in a
   heading, an id with an ampersand), it returns the html untouched and toc "", and the script in the
   browser builds the list as before. */

const VOID = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"]);
const RAW = new Set(["script", "style", "textarea", "title"]);
const CLOSES_P = new Set(["address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figure", "footer", "form",
  "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"]);
const NAMED = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0", mdash: "\u2014", ndash: "\u2013",
  lsquo: "\u2018", rsquo: "\u2019", ldquo: "\u201c", rdquo: "\u201d", hellip: "\u2026", middot: "\u00b7", times: "\u00d7" };

class Unreadable extends Error {}

function decode(s) {
  return s.replace(/&(?:#(\d+)|#[xX]([0-9a-fA-F]+)|([A-Za-z][A-Za-z0-9]*));/g, (m, dec, hex, name) => {
    if (dec || hex) return String.fromCodePoint(dec ? +dec : parseInt(hex, 16));
    if (Object.prototype.hasOwnProperty.call(NAMED, name)) return NAMED[name];
    throw new Unreadable(m);
  });
}

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/* the same slug the browser script used */
const slug = (t) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48);

const ID = /(?:^|\s)id\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))/i;

/* every h2 whose parent element is a <section>: { at: index just after "<h2", id, text }, and the place of the first element
   that carries each id (so a made-up id is never given to a second element) */
function findHeadings(html) {
  const out = [];
  const ids = new Map();
  const stack = [];
  const re = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][a-zA-Z0-9:-]*)((?:"[^"]*"|'[^']*'|[^>"'])*)>/g;
  let m;
  while ((m = re.exec(html))) {
    if (m[0].startsWith("<!--")) continue;
    const closing = m[1] === "/";
    const name = m[2].toLowerCase();
    if (closing) {
      for (let i = stack.length - 1; i >= 0; i--) if (stack[i] === name) { stack.length = i; break; }
      continue;
    }
    const idm0 = m[3].length > 3 ? ID.exec(m[3]) : null;
    if (idm0) { const v = idm0[1] ?? idm0[2] ?? idm0[3]; if (v && !ids.has(v)) ids.set(v, m.index); }
    if (name === "p" || CLOSES_P.has(name)) { if (stack[stack.length - 1] === "p") stack.pop(); }
    if (name === "li" && stack[stack.length - 1] === "li") stack.pop();
    if ((name === "td" || name === "th") && /^(td|th)$/.test(stack[stack.length - 1] || "")) stack.pop();
    if (name === "tr" && stack[stack.length - 1] === "tr") stack.pop();
    if (name === "h2" && stack[stack.length - 1] === "section") {
      const close = html.indexOf("</h2", re.lastIndex);
      if (close < 0) throw new Unreadable("h2 without end");
      const inner = html.slice(re.lastIndex, close).replace(/<!--[\s\S]*?-->/g, "").replace(/<(script|style)\b[\s\S]*?<\/\1\s*>/gi, "").replace(/<[^>]*>/g, "");
      const idm = idm0;
      const id = idm ? (idm[1] ?? idm[2] ?? idm[3]) : "";
      if (idm && !id) throw new Unreadable("empty id");
      if (id.includes("&")) throw new Unreadable("id with a character reference");
      out.push({ at: m.index + 3, id, text: decode(inner).trim() });
    }
    if (VOID.has(name) || m[3].trimEnd().endsWith("/")) continue;
    if (RAW.has(name)) {
      const e = html.toLowerCase().indexOf("</" + name, re.lastIndex);
      if (e < 0) throw new Unreadable("unclosed " + name);
      re.lastIndex = e;
      continue;
    }
    stack.push(name);
  }
  return { hs: out, ids };
}

export function onThisPage(html) {
  try {
    if (!html || !/<h2[\s>]/i.test(html)) return { body: html, toc: "" };
    const { hs, ids } = findHeadings(html);
    if (hs.length < 4) return { body: html, toc: "" };
    const seen = new Map();
    const items = [];
    const adds = [];
    for (const h of hs) {
      if (!h.text) continue;
      let id = h.id || slug(h.text) || "s";
      if (seen.has(id)) { seen.set(id, seen.get(id) + 1); id = id + "-" + seen.get(id); } else seen.set(id, 1);
      if (!h.id) {
        /* an element of the page already has this id (usually the <section> the heading opens): a link to it
           already reaches that element, as it did when the browser gave the heading the same id, and a second
           element with the id is a fault the checks name. If that element comes after the heading, leave it to the browser script. */
        const other = ids.get(id);
        if (other === undefined) adds.push([h.at, id]);
        else if (other > h.at) throw new Unreadable("id " + id + " is used after its heading");
      }
      items.push([id, h.text]);
    }
    if (items.length < 4) return { body: html, toc: "" };
    let body = html;
    for (let i = adds.length - 1; i >= 0; i--) body = body.slice(0, adds[i][0]) + ' id="' + esc(adds[i][1]) + '"' + body.slice(adds[i][0]);
    const toc = '<details class="toc"><summary>On this page \u00b7 ' + items.length + " sections</summary><nav>" +
      items.map(([id, t]) => '<a href="#' + esc(id) + '" data-t="' + esc(t) + '"></a>').join("") + "</nav></details>";
    return { body, toc };
  } catch (e) {
    if (e instanceof Unreadable) return { body: html, toc: "" };
    throw e;
  }
}
