"use strict";

const state = {
  offers: [],
  selectedId: null,
  comparisonRequest: 0,
  questionRequest: 0,
};

const elements = {
  loading: document.querySelector("#loading-state"),
  empty: document.querySelector("#empty-state"),
  error: document.querySelector("#error-state"),
  errorMessage: document.querySelector("#error-message"),
  retry: document.querySelector("#retry-button"),
  offerList: document.querySelector("#offer-list"),
  offerCount: document.querySelector("#offer-count"),
  placeholder: document.querySelector("#analysis-placeholder"),
  result: document.querySelector("#comparison-result"),
  reference: document.querySelector("#reference-summary"),
  success: document.querySelector("#success-state"),
  conflict: document.querySelector("#conflict-state"),
  decisionTitle: document.querySelector("#decision-title"),
  decisionDetail: document.querySelector("#decision-detail"),
  rows: document.querySelector("#comparison-rows"),
  exclusionList: document.querySelector("#exclusion-list"),
  exclusionCount: document.querySelector("#exclusion-count"),
  compareButton: document.querySelector("#compare-button"),
  live: document.querySelector("#analysis-live"),
  questionForm: document.querySelector("#question-form"),
  question: document.querySelector("#question"),
  askButton: document.querySelector("#ask-button"),
  answerPanel: document.querySelector("#answer-panel"),
  answerStatus: document.querySelector("#answer-status"),
  answerIntent: document.querySelector("#answer-intent"),
  answerText: document.querySelector("#answer-text"),
  answerCitations: document.querySelector("#answer-citations"),
};

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function formatEuros(cents) {
  return new Intl.NumberFormat("fr-BE", { style: "currency", currency: "EUR" }).format(cents / 100);
}

function show(element, visible) {
  element.hidden = !visible;
}

function reasonLabel(code) {
  const labels = {
    brand_conflict: "Marque différente",
    variant_conflict: "Variante différente",
    unit_conflict: "Unité incompatible",
    product_conflict: "Produit différent",
    model_non_match: "Correspondance non démontrée",
    insufficient_product_identity: "Description insuffisante",
  };
  return labels[code] || code.replaceAll("_", " ");
}

async function fetchJSON(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    const message = payload.detail?.code || `Erreur HTTP ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

function renderOffers() {
  elements.offerList.replaceChildren();
  elements.offerCount.textContent = String(state.offers.length).padStart(2, "0");
  for (const offer of state.offers) {
    const button = node("button", "offer-button");
    button.type = "button";
    button.dataset.offerId = offer.id;
    button.setAttribute("aria-current", String(offer.id === state.selectedId));

    const top = node("span", "offer-topline");
    top.append(node("span", "", offer.supplier), node("span", "", formatEuros(offer.price_cents)));
    const meta = node("span", "offer-meta");
    meta.append(
      node("span", "", `${offer.pack} × ${offer.quantity} ${offer.unit}`),
      node("span", "", offer.variant),
    );
    button.append(top, meta);
    button.addEventListener("click", () => selectOffer(offer.id));
    elements.offerList.append(button);
  }
}

function summaryCell(label, value) {
  const cell = node("div");
  cell.append(node("small", "", label), node("strong", "", value));
  return cell;
}

function renderReference(report) {
  const offer = report.reference;
  const price = report.reference_pricing;
  elements.reference.replaceChildren(
    summaryCell("Référence", `${offer.supplier} · ${offer.name}`),
    summaryCell("Prix du lot", formatEuros(offer.price_cents)),
    summaryCell("Par article", `${price.item_price_cents} c`),
    summaryCell(`Pour 100 ${offer.unit}`, `${price.price_per_100_cents} c`),
  );
}

function renderComparableRows(items, reference) {
  elements.rows.replaceChildren();
  for (const item of items) {
    const offer = item.offer;
    const row = node("tr");
    const delta = item.pack_price_delta_cents;
    const sameSize = offer.pack * offer.quantity === reference.pack * reference.quantity;
    const deltaText = !sameSize ? "Voir prix / 100" : delta < 0 ? `− ${formatEuros(Math.abs(delta))}` : `+ ${formatEuros(delta)}`;
    const cells = [
      offer.supplier,
      `${offer.pack} × ${offer.quantity} ${offer.unit}`,
      formatEuros(offer.price_cents),
      `${item.pricing.item_price_cents} c`,
      `${item.pricing.price_per_100_cents} c`,
      deltaText,
    ];
    cells.forEach((value, index) => {
      const cell = node("td", index === 5 && sameSize && delta < 0 ? "price-good" : "", value);
      row.append(cell);
    });
    elements.rows.append(row);
  }
}

function renderExclusions(items) {
  elements.exclusionList.replaceChildren();
  elements.exclusionCount.textContent = String(items.length).padStart(2, "0");
  for (const item of items) {
    const entry = node("li");
    entry.append(
      node("strong", "", `${item.offer.supplier} · ${item.offer.id}`),
      node("span", "reason-tag", item.reason_codes.map(reasonLabel).join(" · ")),
    );
    elements.exclusionList.append(entry);
  }
}

function renderComparison(report) {
  show(elements.placeholder, false);
  show(elements.result, true);
  renderReference(report);
  renderComparableRows(report.comparables, report.reference);
  renderExclusions(report.excluded);

  const hasComparable = report.status === "comparable_found";
  show(elements.success, hasComparable);
  show(elements.conflict, !hasComparable);
  if (hasComparable) {
    if (report.best_comparable_ids.length > 1) {
      const count = report.best_comparable_ids.length;
      elements.decisionTitle.textContent = "Égalité de prix unitaire";
      elements.decisionDetail.textContent = `${count} offres au prix minimum. Comparez les conditions avant de choisir.`;
      elements.live.textContent = `${count} offres à égalité. Aucun fournisseur privilégié.`;
      return;
    }
    elements.decisionTitle.textContent = "Offre à vérifier";
    const best = report.comparables.find(item => item.offer.id === report.best_comparable_id);
    const probability = Math.round(best.matching.probability * 100);
    elements.decisionDetail.textContent = `${best.offer.supplier} · score du modèle ${probability}/100 · équivalence à confirmer`;
  }
  elements.live.textContent = hasComparable
    ? `${report.comparables.length} proposition(s) à vérifier.`
    : "Aucun lot comparable démontré.";
}

async function compareSelected() {
  if (!state.selectedId) return;
  const request = ++state.comparisonRequest;
  elements.compareButton.disabled = true;
  show(elements.result, false);
  elements.live.textContent = "Comparaison en cours.";
  try {
    const report = await fetchJSON(`/compare/${encodeURIComponent(state.selectedId)}`);
    if (request === state.comparisonRequest) renderComparison(report);
  } catch (error) {
    if (request !== state.comparisonRequest) return;
    elements.live.textContent = `Comparaison impossible : ${error.message}`;
    show(elements.placeholder, true);
    show(elements.result, false);
  } finally {
    if (request === state.comparisonRequest) elements.compareButton.disabled = false;
  }
}

async function selectOffer(identifier) {
  state.selectedId = identifier;
  invalidateAnswer();
  renderOffers();
  elements.question.disabled = false;
  elements.askButton.disabled = false;
  elements.compareButton.disabled = false;
  elements.answerPanel.hidden = true;
  await compareSelected();
}

async function loadOffers() {
  show(elements.loading, true);
  show(elements.empty, false);
  show(elements.error, false);
  try {
    const payload = await fetch("/offers").then((response) => {
      if (!response.ok) throw new Error(`Erreur HTTP ${response.status}`);
      return response.json();
    });
    state.offers = payload.offers;
    renderOffers();
    show(elements.empty, state.offers.length === 0);
    if (state.offers.length > 0) await selectOffer(state.offers[0].id);
  } catch (error) {
    elements.errorMessage.textContent = error.message;
    show(elements.error, true);
  } finally {
    show(elements.loading, false);
  }
}

function renderCitations(citations) {
  elements.answerCitations.replaceChildren();
  for (const citation of citations) {
    elements.answerCitations.append(
      node("li", "", `${citation.supplier} · ${citation.source}`),
    );
  }
}

function invalidateAnswer() {
  state.questionRequest++;
  elements.askButton.disabled = !state.selectedId;
  show(elements.answerPanel, false);
}

elements.question.addEventListener("input", invalidateAnswer);

async function askQuestion(event) {
  event.preventDefault();
  if (!state.selectedId || !elements.question.value.trim()) return;
  const request = ++state.questionRequest;
  show(elements.answerPanel, false);
  elements.askButton.disabled = true;
  elements.answerPanel.classList.remove("is-refusal");
  try {
    const payload = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: elements.question.value, offer_id: state.selectedId }),
    }).then(async (response) => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail?.[0]?.msg || `Erreur HTTP ${response.status}`);
      return body;
    });
    if (request !== state.questionRequest) return;
    elements.answerStatus.textContent = payload.status === "answered" ? "Réponse sourcée" : "Refus prudent";
    elements.answerIntent.textContent = payload.intent;
    elements.answerText.textContent = payload.answer;
    elements.answerPanel.classList.toggle("is-refusal", payload.status !== "answered");
    renderCitations(payload.citations);
    show(elements.answerPanel, true);
  } catch (error) {
    if (request !== state.questionRequest) return;
    elements.answerStatus.textContent = "Erreur";
    elements.answerIntent.textContent = "requête";
    elements.answerText.textContent = error.message;
    elements.answerPanel.classList.add("is-refusal");
    elements.answerCitations.replaceChildren();
    show(elements.answerPanel, true);
  } finally {
    if (request === state.questionRequest) elements.askButton.disabled = false;
  }
}

elements.retry.addEventListener("click", loadOffers);
elements.compareButton.addEventListener("click", compareSelected);
elements.questionForm.addEventListener("submit", askQuestion);
for (const suggestion of document.querySelectorAll("[data-question]")) {
  suggestion.addEventListener("click", () => {
    invalidateAnswer();
    elements.question.value = suggestion.dataset.question;
    elements.question.focus();
  });
}

loadOffers();
