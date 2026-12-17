import { readCSV, cents, count } from "./csv.mjs";
import model from "./model.mjs";
const header =
  "id,fournisseur,produit,marque,variante,lot,quantite,unite,prix_eur";
export function load(text) {
  return readCSV(
    text,
    header,
    ([id, supplier, name, brand, variant, pack, quantity, unit, price]) => {
      if (!["g", "ml"].includes(unit)) throw Error("unité attendue en g ou ml");
      if (![name, brand, variant].every(fold) || !cents(price))
        throw Error("libellé ou prix incorrect");
      return {
        id,
        supplier,
        name,
        brand,
        variant,
        pack: count(pack, "lot", 1),
        quantity: count(quantity, "format", 1),
        unit,
        price: cents(price),
      };
    },
    500,
  );
}
const fold = (s) =>
  (
    s
      .normalize("NFKD")
      .toLowerCase()
      .replace(/\p{M}/gu, "")
      .replaceAll("ß", "ss")
      .match(/[a-z0-9]+/g) || []
  ).join(" ");
function variant(s) {
  const key = fold(s);
  return Object.hasOwn(model.aliases, key) ? model.aliases[key] : key;
}
function tokens(o) {
  const skip = new Set([
    ...model.stop,
    ...Object.keys(model.aliases).join(" ").split(" "),
    ...fold(o.brand + " " + o.variant).split(" "),
  ]);
  return new Set(
    fold(o.name)
      .split(" ")
      .filter((t) => t && !skip.has(t) && !/^\d+$/.test(t)),
  );
}
// Longest common contiguous blocks, breaking ties by the first offsets.
function similarity(a, b) {
  function matches(i0, i1, j0, j1) {
    let best = 0,
      ai = 0,
      bj = 0;
    let last = [];
    for (let i = i0; i < i1; i++) {
      const next = [];
      for (let j = j0; j < j1; j++) {
        if (a[i] !== b[j]) continue;
        const length = (last[j - 1] || 0) + 1;
        next[j] = length;
        if (length > best) {
          best = length;
          ai = i - length + 1;
          bj = j - length + 1;
        }
      }
      last = next;
    }
    if (!best) return 0;
    return (
      best + matches(i0, ai, j0, bj) + matches(ai + best, i1, bj + best, j1)
    );
  }
  return (2 * matches(0, a.length, 0, b.length)) / (a.length + b.length);
}
const ratio = (a, b) => Math.min(a, b) / Math.max(a, b);
export function predict(a, b) {
  const left = tokens(a),
    right = tokens(b);
  const common = [...left].filter((t) => right.has(t)).length;
  const features = [
    +(fold(a.brand) === fold(b.brand)),
    +(variant(a.variant) === variant(b.variant)),
    +(a.unit === b.unit),
    common / (left.size + right.size - common || 1),
    similarity(fold(a.name), fold(b.name)),
    ratio(a.pack, b.pack),
    ratio(a.quantity, b.quantity),
    ratio(a.quantity * a.pack, b.quantity * b.pack),
    +(a.pack === b.pack),
    +(a.quantity === b.quantity),
  ];
  const z = features.reduce(
    (n, x, i) => n + ((x - model.mean[i]) / model.scale[i]) * model.weights[i],
    model.bias,
  );
  return 1 / (1 + Math.exp(-z));
}
export function compare(a, b) {
  if (a.id === b.id) return { reason: "Référence" };
  if (fold(a.brand) !== fold(b.brand)) return { reason: "Autre marque" };
  if (variant(a.variant) !== variant(b.variant))
    return { reason: "Autre variante" };
  if (a.unit !== b.unit || a.pack !== b.pack || a.quantity !== b.quantity)
    return { reason: "Autre format" };
  // An exact catalog label needs no fuzzy inference. Format and variant checks still apply.
  if (
    a.name === b.name &&
    a.brand === b.brand &&
    a.variant === b.variant &&
    tokens(a).size
  )
    return { reason: "Libellé identique", difference: b.price - a.price };
  // Keep numerical claims (e.g. percentages) outside the packaging comparison.
  const numbers = (offer) =>
    offer.name
      .toLowerCase()
      .replace(/\b\d+\s*(?:ml|cl|g|kg)\b/g, "")
      .replace(/\b\d+\s*[×x]|pack de \d+\b/g, "")
      .match(/\d+(?:[.,]\d+)?%?/g)
      ?.join(" ") || "";
  if (numbers(a) !== numbers(b)) return { reason: "À vérifier" };
  const score = predict(a, b);
  const left = tokens(a),
    right = tokens(b);
  // Keep differences such as "avec" / "sans" visible even when the model would ignore them.
  const flags = (s) =>
    fold(s)
      .split(" ")
      .filter((t) =>
        ["avec", "sans", "non", "no", "free", "without"].includes(t),
      )
      .join(" ");
  if (
    !left.size ||
    left.size !== right.size ||
    [...left].some((t) => !right.has(t)) ||
    flags(a.name) !== flags(b.name) ||
    score < 0.45
  )
    return { reason: "À vérifier", score };
  return { reason: "Lot similaire", score, difference: b.price - a.price };
}
export function invoice(offer, qty, amount) {
  return cents(amount) - offer.price * count(qty, "nombre de lots", 1);
}
