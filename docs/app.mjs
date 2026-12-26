import { $, el, money, signed, metric, select, table, boot } from "./ui.mjs";
import { compare, invoice } from "./engine.mjs";
boot(({ rows }) => {
  const options = rows.map((o) => [
    o.id,
    o.supplier + " · " + o.name + " (" + o.id + ")",
  ]);
  const lookup = (id) => rows.find((o) => o.id === id);
  const detail = el("div");
  const picker = select("Offre de référence", options, rows[0].id, (id) =>
    draw(lookup(id)),
  );
  const result = el("div", "bill");
  const note = el(
    "small",
    "muted",
    "Écart = montant facturé moins montant attendu. Comparez les mêmes bases de prix, hors frais.",
  );
  function input(label, value) {
    const field = el("input");
    field.inputMode = "decimal";
    field.value = value;
    field.maxLength = 12;
    field.autocomplete = "off";
    field.oninput = recompute;
    return el("label", "field", label, field);
  }
  const quantity = input("Nombre de lots", "12"),
    billed = input("Total facturé (€)", "54,00");
  const supplier = select(
    "Offre facturée",
    options,
    rows[1]?.id || rows[0].id,
    recompute,
  );
  function recompute() {
    try {
      const offer = lookup(supplier.lastChild.value);
      const diff = invoice(
        offer,
        quantity.lastChild.value,
        billed.lastChild.value,
      );
      result.replaceChildren(
        el(
          "span",
          "",
          "Attendu · " + money(offer.price * Number(quantity.lastChild.value)),
        ),
        el("strong", "", diff === 0 ? "Montant conforme" : signed(diff)),
        el(
          "span",
          "",
          diff > 0
            ? "Surplus facturé"
            : diff < 0
              ? "Sous le montant attendu"
              : "Écart nul",
        ),
      );
    } catch {
      result.replaceChildren(
        el(
          "span",
          "",
          "Saisissez un nombre entier de lots et un prix avec deux décimales au maximum.",
        ),
      );
    }
  }
  result.role = "status";
  const bill = el(
    "section",
    "box",
    el("h2", "", "Contrôle de facture"),
    el("div", "form", supplier, quantity, billed, result),
    note,
  );
  function draw(ref) {
    const matched = rows.map((o) => ({ o, ...compare(ref, o) }));
    const candidates = matched
      .filter((r) => r.difference !== undefined)
      .sort((a, b) => a.difference - b.difference);
    const best = candidates[0];
    const tied = candidates.filter((item) => item.difference === best.difference).length;
    const stats = el(
      "section",
      "stats",
      metric(
        "Prix de référence",
        money(ref.price),
        ref.supplier + " · " + ref.pack + " × " + ref.quantity + " " + ref.unit,
        "featured",
      ),
      metric(
        "Lot similaire le moins cher",
        best ? money(best.o.price) : "Aucun",
        tied > 1
          ? tied + " lots à égalité"
          : best ? best.o.supplier + " · " + best.o.id : "Comparer manuellement",
      ),
      metric(
        "Écart par lot",
        best ? signed(best.difference) : "N/D",
        best ? "Par rapport à " + ref.supplier : "Aucun lot retenu",
      ),
    );
    const [list, , appendRow] = table([
      "Fournisseur",
      "Article",
      "Format",
      "Prix du lot",
      "Écart",
      "Comparaison",
    ]);
    for (const { o, reason, score, difference } of matched) {
      const similar = difference !== undefined;
      appendRow(
        el(
          "tr",
          o === ref ? "ref" : "",
          el(
            "td",
            "",
            el("strong", "", o.supplier),
            el("small", "", o.id + " · ligne " + o.line),
          ),
          el("td", "", o.name, el("small", "", o.brand + " · " + o.variant)),
          el("td", "", o.pack + " × " + o.quantity + " " + o.unit),
          el("td", "", money(o.price)),
          el("td", "", similar ? signed(difference) : "–"),
          el(
            "td",
            "",
            el(
              "span",
              "tag " + (o === ref ? "neutral" : similar ? "" : "warn"),
              reason,
            ),
            score !== undefined
              ? el(
                  "small",
                  "",
                  "Score du modèle " + score.toFixed(2).replace(".", ","),
                )
              : "",
          ),
        ),
      );
    }
    detail.replaceChildren(
      stats,
      el(
        "section",
        "box",
        el(
          "div",
          "head",
          el("h2", "", "Comparaison des lots"),
          el(
            "span",
            "muted",
            candidates.length +
              (candidates.length > 1 ? " lots similaires" : " lot similaire"),
          ),
        ),
        list,
        el(
          "p",
          "muted",
          "Le score de similarité est indicatif. Vérifiez le libellé et la composition avant toute substitution. Les lots de format différent sont exclus.",
        ),
      ),
    );
  }
  if ($("#source").textContent.startsWith("Votre")) {
    quantity.lastChild.value = "1";
    billed.lastChild.value = ((rows[1] || rows[0]).price / 100)
      .toFixed(2)
      .replace(".", ",");
  }
  const top = el(
    "div",
    "picker",
    picker,
    el(
      "p",
      "muted",
      "Même marque, variante, quantité et nombre d’unités. Toute décision reste à valider.",
    ),
  );
  $("#view").replaceChildren(top, detail, bill);
  $("#view").before($("#issues"));
  draw(rows[0]);
  recompute();
});
