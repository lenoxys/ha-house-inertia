/* House inertia: sidebar panel. One graph per zone: deviation to the setpoint, projection with its uncertainty,
 * the equilibrium (what the room would reach without thermal mass) and the events as point markers.
 * Data: websocket command house_inertia/zones (see the integration), refreshed every 5 minutes. No dependencies. */
const T = {
  fr: {
    title: "L'inertie, c'est l'espace entre ce que la maison reçoit et ce qu'elle ressent",
    intro: "Une seule courbe : l'écart à la consigne. La bande colorée montre où la pièce <b style=\"color:var(--warm)\">se charge</b> (elle va encore monter) ou <b style=\"color:var(--cool)\">restitue</b> (elle va encore baisser). À droite de « maintenant », c'est une projection.",
    steps: {start: "Démarrage", history: "Lecture de l'historique", fit: "Calcul de la pièce {z}", house: "Bilan de la maison", projection: "Projection sur 48 h"}, loading: "Chargement…", err: "Impossible de charger les données.", failed: "Le calcul a échoué", failedHint: "Détails : Paramètres → Système → Journaux (house_inertia).", stale: "Dernier calcul en échec, données du {t}", retry: "Réessayer", computing: "Premier calcul en cours…",  empty: "Aucune zone configurée.",
    reconf: "Reconfigurer", now: "maintenant", set: "consigne", ref: "référence", outFrame: "équilibre hors cadre",
    lanes: {stove: "Poêle", heat: "Chauffage", setpoint: "Consigne", open: "Ouvertures", sun: "Soleil"},
    learn: "apprentissage {n}/{m} h", aria: "Écart de température à la consigne, 24 h passées et 48 h projetées",
    kNow: "Écart maintenant ({t})", kUp: "Tension : la pièce va encore monter", kDown: "Tension : la pièce va encore baisser",
    kBack: "Retour dans ±0,5 °C de la consigne", inside: "déjà dedans", never: "pas avant 48 h", kPeak: "Écart max prévu ({t})",
    proj: "projection", dev: "Écart", eq: "Équilibre", out: "Extérieur", heat: "Chauffe", unc: "Incertitude",
    lMeas: "Écart réel (mesuré)", lProj: "Projection", lEq: "Équilibre (sans inertie)", lCharge: "Charge", lRest: "Restitution", lUnc: "Incertitude (±1 σ)",
    how: "Comment lire le graphe",
    h1: "La ligne 0 est la consigne (ou la référence si la pièce n'en a pas). Au-dessus, trop chaud ; en dessous, trop froid.",
    h2: "L'équilibre (pointillé fin) est la température que la pièce atteindrait si elle n'avait aucune masse.",
    h3: "Plus la bande est large, plus la maison « retient » : une grande bande orange annonce une montée qui va continuer même chauffage coupé. La zone grise autour de la projection est l'incertitude.",
    h4: "Les repères du haut situent les évènements, une ligne par type ; pleins à gauche de « maintenant » (passés), creux à droite (prévus).",
    quality: {A: "bonne", B: "moyenne", C: "pas encore fiable"}, nbr: "pièce voisine", held: " (7 jours réservés)", masked: "poêle : heures exclues du calcul", fastTau: "rapide",
    resLearn: "Apprentissage en cours : {n}/{m} h de données.", resNone: "Non identifiable : les données ne permettent pas encore de caler un modèle.",
    stoveKw: "Poêle ~{v} kW", heatKw: "Poêle / apports ~{v} kW",
    adv: "Relance conseillée {t} (sans poêle {n})", advStove: "poêle ce soir : {v} kWh de circuit évités", advCold: "{z} : {v} vers {t}", advPre: "{z} : relance {t} pour {v} à {s}",
    house: "Ancienne maison", hLoss: "pertes {v} W/K", hRate: "perd {v} °C/h à 10 °C d'écart avec l'extérieur", hC: "capacité {v} kWh/K", hTau: "inertie {v} h",
    hKwh: "sur {d} jours : pertes {loss} kWh · poêle {stove} · électricité {grid} · circuit fioul {circuit} · soleil {sun}",
    q: "qualité", e24: "erreur à 24 h", used: "{n} h utilisées", noEff: "sans effet : {l}",
  },
  en: {
    title: "Inertia is the gap between what the house receives and what it feels",
    intro: "A single curve: the deviation from the setpoint. The coloured band shows where the room is <b style=\"color:var(--warm)\">charging</b> (it will still rise) or <b style=\"color:var(--cool)\">releasing</b> (it will still fall). Right of “now” is a projection.",
    steps: {start: "Starting", history: "Reading the history", fit: "Fitting room {z}", house: "House energy balance", projection: "48 h projection"}, loading: "Loading…", err: "Could not load the data.", failed: "The calculation failed", failedHint: "Details: Settings → System → Logs (house_inertia).", stale: "The last calculation failed, data from {t}", retry: "Retry", computing: "First calculation running…",  empty: "No zone configured.",
    reconf: "Reconfigure", now: "now", set: "setpoint", ref: "reference", outFrame: "equilibrium off the chart",
    lanes: {stove: "Stove", heat: "Heating", setpoint: "Setpoint", open: "Openings", sun: "Sun"},
    learn: "learning {n}/{m} h", aria: "Temperature deviation from the setpoint, past 24 h and projected 48 h",
    kNow: "Deviation now ({t})", kUp: "Tension: the room will keep rising", kDown: "Tension: the room will keep falling",
    kBack: "Back within ±0.5 °C of the setpoint", inside: "already inside", never: "not within 48 h", kPeak: "Max projected deviation ({t})",
    proj: "projection", dev: "Deviation", eq: "Equilibrium", out: "Outdoor", heat: "Heating", unc: "Uncertainty",
    lMeas: "Actual deviation (measured)", lProj: "Projection", lEq: "Equilibrium (no inertia)", lCharge: "Charging", lRest: "Releasing", lUnc: "Uncertainty (±1 σ)",
    how: "How to read the graph",
    h1: "The 0 line is the setpoint (or the reference when the room has none). Above is too warm, below too cold.",
    h2: "The equilibrium (thin dotted line) is the temperature the room would reach with no thermal mass at all.",
    h3: "The wider the band, the more the house “holds”: a big orange band means a rise that will continue even with the heating off. The grey area around the projection is the uncertainty.",
    h4: "The markers on top locate events, one lane per type; filled left of “now” (past), hollow right of it (expected).",
    quality: {A: "good", B: "fair", C: "not reliable yet"}, nbr: "neighbour room", held: " (7 held-out days)", masked: "stove: hours left out of the fit", fastTau: "fast",
    resLearn: "Learning: {n}/{m} h of data so far.", resNone: "Not identifiable: the data cannot yet support a model.",
    stoveKw: "Stove ~{v} kW", heatKw: "Stove / other heat ~{v} kW",
    adv: "Advised restart {t} (without the stove {n})", advStove: "stove tonight: {v} kWh of circuit heat saved", advCold: "{z}: {v} around {t}", advPre: "{z}: restart {t} for {v} at {s}",
    house: "Circuit-heated house", hLoss: "loss {v} W/K", hRate: "loses {v} °C/h at 10 °C from outdoors", hC: "capacity {v} kWh/K", hTau: "inertia {v} h",
    hKwh: "over {d} days: loss {loss} kWh · stove {stove} · electricity {grid} · oil circuit {circuit} · sun {sun}",
    q: "quality", e24: "error at 24 h", used: "{n} h used", noEff: "no effect: {l}",
  },
};
const TYPES = ["stove", "heat", "setpoint", "open", "sun"];
const EVC = {stove: "var(--stv)", heat: "var(--warm)", setpoint: "var(--ppl)", open: "var(--cool)", sun: "var(--sun)"};
const QC = {A: "#2b8a3e", B: "#e0a100", C: "#d63a3a"};
const fmtT = v => v == null ? "–" : nf(v) + " °C";
const unsure = z => !["A", "B"].includes(z.fit?.quality); // tau and equilibrium are not trustworthy yet: hide them
let LANG = "en";
const tr = (k, o) => String(T[LANG][k]).replace(/\{(\w+)\}/g, (_, a) => (o && o[a] != null ? o[a] : ""));
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const nf = (v, d = 1) => (LANG === "fr" ? v.toFixed(d).replace(".", ",") : v.toFixed(d));
const sg = (v, d = 1) => (v > 0.04 ? "+" : v < -0.04 ? "−" : "") + nf(Math.abs(v), d);
const fmt = v => sg(v) + " °C";
const nz = v => v != null && Number.isFinite(v);
// Pure helpers (unit-tested from node through globalThis.__HI_TEST).
const refAt = (z, i) => (nz(z.set?.[i]) ? z.set[i] : z.ref);
const dev = (z, arr, i) => (nz(arr?.[i]) ? arr[i] - refAt(z, i) : null);
// Group sorted x positions that are closer than `gap` px to the previous one: returns arrays of items.
function group(items, xOf, gap = 8) {
  const out = [];
  [...items].sort((a, b) => xOf(a) - xOf(b)).forEach(it => {
    const g = out[out.length - 1];
    if (g && xOf(it) - xOf(g[g.length - 1]) < gap) g.push(it); else out.push([it]);
  });
  return out;
}
// First index >= ni whose projected deviation is within tol; 0 when already inside, null when never.
function backIn(z, ni, tol = 0.5) {
  const d = i => (i <= ni ? dev(z, z.temp, i) : dev(z, z.proj, i));
  if (Math.abs(d(ni)) <= tol) return 0;
  for (let i = ni + 1; i < z.proj.length; i++) { const v = d(i); if (v != null && Math.abs(v) <= tol) return i - ni; }
  return null;
}
function peak(z, ni) {
  let b = null;
  for (let i = ni; i < z.proj.length; i++) { const v = dev(z, z.proj, i); if (v != null && (b == null || Math.abs(v) > Math.abs(b.v))) b = {i, v}; }
  return b;
}
// Index runs where every given accessor is non-null (breaks the line / area at gaps).
function runs(from, to, ...fs) {
  const r = []; let c = null;
  for (let i = from; i <= to; i++) {
    if (fs.every(f => nz(f(i)))) (c || (c = r[r.push([]) - 1])).push(i); else c = null;
  }
  return r;
}
if (globalThis.__HI_TEST) globalThis.__HI_TEST.h = {dev, group, backIn, peak, runs, refAt};

const CSS = `
:host{display:block;min-height:100%;background:var(--primary-background-color,#f6f4ef);color:var(--primary-text-color,#16181d);font:14px/1.5 var(--paper-font-body1_-_font-family,system-ui,sans-serif);
--bg:var(--card-background-color,#fff);--ink:var(--primary-text-color,#16181d);--mute:var(--secondary-text-color,#5d6470);--rule:var(--divider-color,#e4e6ea);--soft:var(--secondary-background-color,#f4f5f7);
--warm:#e8590c;--cool:#1c6fd1;--sun:#c99400;--ppl:#7b5cc4;--stv:#c92a2a}
:host([dark]){--warm:#ff8a3d;--cool:#5aa5ff;--sun:#f0c03a;--ppl:#a58cf0;--stv:#ff6b6b}
*{box-sizing:border-box;min-width:0}
main{max-width:1240px;margin:0 auto;padding:16px}
h1{font-size:clamp(22px,3.4vw,34px);line-height:1.12;margin:0 0 8px;font-weight:700;text-wrap:balance}
h2{font-size:17px;margin:0 0 6px}p{margin:0 0 10px;max-width:70ch}.mute{color:var(--mute)}
.house{margin:0 0 8px;font-size:14px}.house b{font-weight:700}.chips button.c{opacity:.6}
.chips{display:flex;gap:8px;overflow-x:auto;padding:4px 0 10px}
.chips button{flex:none;display:inline-flex;align-items:center;gap:8px;font:inherit;font-weight:600;min-height:40px;padding:8px 14px;border-radius:999px;border:1px solid var(--rule);background:var(--soft);color:var(--ink);cursor:pointer}
.chips button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
button:focus-visible{outline:2px solid var(--warm);outline-offset:2px}
.dot{width:10px;height:10px;border-radius:50%;background:#9aa2ad;flex:none}
.card{background:var(--bg);border:1px solid var(--rule);border-radius:12px;padding:8px}
.fig{position:relative;height:clamp(360px,56vh,520px)}
.fig>svg{position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y}
.tip{position:absolute;pointer-events:none;background:var(--bg);border:1px solid var(--rule);border-radius:8px;padding:8px 10px;font-size:13px;line-height:1.45;box-shadow:0 4px 16px rgb(0 0 0/.18);opacity:0;transition:opacity .12s;white-space:nowrap;z-index:2}
.msg{padding:24px;text-align:center;color:var(--mute)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--mute);margin:8px 0}
.legend span{display:inline-flex;align-items:center;gap:6px}.sw{display:inline-block;width:18px;height:10px;border-radius:2px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--rule);border:1px solid var(--rule);border-radius:12px;overflow:hidden;margin:10px 0}
.kpi{background:var(--bg);padding:12px 14px}.kpi .v{font-size:clamp(20px,2.6vw,28px);font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap}.kpi .l{font-size:13px;color:var(--mute)}
.res{margin:0 0 16px}
.read{border-top:1px solid var(--rule);padding-top:14px}.read ol{margin:0;padding-left:20px}.read li{margin-bottom:6px;max-width:80ch}
@media(max-width:760px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
[hidden]{display:none!important}`;

class HouseInertiaPanel extends HTMLElement {
  constructor() {
    super();
    this.sr = this.attachShadow({mode: "open"});
    this.sr.innerHTML = `<style>${CSS}</style><main><button id="rc" type="button" style="float:right;font:inherit;font-size:13px;padding:4px 12px;border-radius:999px;border:1px solid var(--rule);background:var(--soft);color:var(--ink);cursor:pointer"></button><h1 id="ti"></h1><p class="mute" id="in"></p>
<p class="house" id="house" hidden></p><div class="chips" id="chips" role="toolbar"></div>
<div class="card"><div class="msg" id="msg"></div><div class="fig" id="fig" hidden><svg id="svg" role="img"></svg><div class="tip" id="tip"></div></div></div>
<div class="legend" id="lg"></div><div class="kpis" id="kp"></div><p class="res" id="res"></p>
<section class="read"><h2 id="rh"></h2><ol id="rl"></ol></section></main>`;
    this.$ = id => this.sr.getElementById(id);
    this.zones = null; this.data = null; this.state = "loading";
    this.$("rc").addEventListener("click", () => this.wizard());
    this._ro = new ResizeObserver(() => this.draw());
    this._ro.observe(this.$("fig"));
    this.$("svg").addEventListener("pointermove", e => this.hover(e));
    this.$("svg").addEventListener("pointerleave", () => this.unhover());
    this._vis = () => { if (document.visibilityState === "visible") this.poll(); };
  }
  set hass(h) {
    this._hass = h;
    this.toggleAttribute("dark", !!h.themes?.darkMode);
    const lang = (h.locale?.language || h.language || "en").startsWith("fr") ? "fr" : "en";
    if (lang !== LANG || !this._i18n) { LANG = lang; this.i18n(); }
    if (this._wiz) this._wiz.hass = h;
    if (!this._timer && !this._wiz) { this.checkSetup(); this.poll(); this._timer = setInterval(() => this.poll(), 300000); }
  }
  set narrow(v) { this._narrow = !!v; this.draw(); }
  set panel(_) {}
  connectedCallback() { document.addEventListener("visibilitychange", this._vis); }
  disconnectedCallback() { document.removeEventListener("visibilitychange", this._vis); clearInterval(this._timer); this._timer = null; }

  i18n() {
    this._i18n = true;
    this.$("ti").textContent = tr("title"); this.$("in").innerHTML = tr("intro");
    this.$("rh").textContent = tr("how"); this.$("rc").textContent = tr("reconf");
    this.$("rl").innerHTML = ["h1", "h2", "h3", "h4"].map(k => `<li>${tr(k)}</li>`).join("");
    const ln = (extra, c = "var(--ink)") => `<svg width="22" height="10" aria-hidden="true"><line x1="0" y1="5" x2="22" y2="5" stroke="${c}" ${extra}/></svg>`;
    const sw = (c, o) => `<i class="sw" style="background:${c};opacity:${o}"></i>`;
    this.$("lg").innerHTML = [ln('stroke-width="2.5"') + tr("lMeas"), ln('stroke-width="2.5" stroke-dasharray="5 4"') + tr("lProj"),
      ln('stroke-width="1.2" stroke-dasharray="2 3"', "var(--mute)") + tr("lEq"), sw("var(--warm)", .4) + tr("lCharge"),
      sw("var(--cool)", .4) + tr("lRest"), sw("var(--ink)", .12) + tr("lUnc")].map(s => `<span>${s}</span>`).join("");
    this.$("svg").setAttribute("aria-label", tr("aria"));
    this.render();
  }
  // First run (setup not done) or "Reconfigure": the setup assistant takes the whole page instead of the panel.
  async checkSetup() {
    try { if (!(await this._hass.callWS({type: "house_inertia/wizard/discover"})).setup_done) this.wizard(); } catch (_) {}
  }
  async wizard() {
    if (this._wiz) return;
    await import("/house_inertia_static/wizard.js");
    const w = this._wiz = document.createElement("house-inertia-wizard");
    w.addEventListener("house-inertia-wizard-done", () => { w.remove(); this._wiz = null; this.sr.querySelector("main").hidden = false; this.poll(); });
    this.sr.querySelector("main").hidden = true; this.sr.appendChild(w); w.hass = this._hass;
  }
  async poll() {
    if (!this._hass || this._busy) return;
    this._busy = true;
    try {
      const r = await this._hass.connection.sendMessagePromise({type: "house_inertia/zones"});
      this.fail = r?.error || null;  // a failed fit or projection: shown, never hidden behind "loading"
      if (r?.computing) { this.prog = r.computing; this.state = "computing"; }
      else if (r?.error && !r.zones) this.state = "failed";
      else { this.data = r; this.state = this.data?.zones?.length ? "ok" : "empty"; }
    } catch (e) { this.state = e?.code === "not_ready" ? "computing" : "err"; this.errMsg = e?.message || e?.code || ""; }
    this._busy = false;
    this.render();
    if (this.state === "computing") setTimeout(() => this.poll(), 3000);
  }
  zone() {
    const zs = this.data?.zones || [];
    let name = null; try { name = localStorage.getItem("house_inertia_zone"); } catch (_) {}
    return zs.find(z => z.name === name) || zs[0];
  }
  pick(name) { try { localStorage.setItem("house_inertia_zone", name); } catch (_) {} this.render(); }

  render() {
    if (!this._i18n) return;
    const ok = this.state === "ok", z = ok && this.zone();
    this.$("msg").hidden = ok; this.$("fig").hidden = !ok;
    this.$("msg").textContent = tr(this.state === "ok" ? "loading" : this.state);
    if (this.state === "failed" || this.state === "err") {  // the error itself, where to read more, and a retry
      const m = this.state === "failed" ? this.fail?.message : this.errMsg;
      this.$("msg").innerHTML = `<div style="color:var(--error-color,#d63a3a);font-weight:600">⚠ ${esc(tr(this.state === "failed" ? "failed" : "err"))}</div>`
        + (m ? `<div style="margin:6px 0;font-family:monospace;font-size:12px">${esc(m)}</div>` : "")
        + `<div class="mute">${esc(tr("failedHint"))}</div><button id="retry" style="margin-top:10px">${esc(tr("retry"))}</button>`;
      this.$("msg").querySelector("#retry").onclick = async () => {
        try { if (this.state === "failed") await this._hass.callWS({type: "house_inertia/retry"}); } catch (_) {}
        this.state = "computing"; this.prog = {step: "start", done: 0}; this.render(); this.poll(); };
    }
    if (this.state === "computing" && this.prog) {  // where the first fit is: a bar and its step
      const p = this.prog, label = (T[LANG].steps[p.step] || p.step).replace("{z}", p.zone || "");
      this.$("msg").innerHTML = `<progress max="1" value="${Number(p.done) || 0}" style="width:min(420px,80%);height:10px"></progress>`
        + `<div>${esc(label)} · ${Math.round((Number(p.done) || 0) * 100)} %</div>`;
    }
    ["lg", "kp", "res"].forEach(id => (this.$(id).hidden = !ok));
    const h = ok && this.data.house, r0 = v => v == null ? "–" : nf(v, 0);
    const a = (ok && this.data.advice) || {}, hm = t => new Date(t * 1000).toLocaleTimeString(LANG, {hour: "2-digit", minute: "2-digit"});
    const adv = [a.restart ? tr("adv", {t: hm(a.restart), v: fmtT(a.wake_temp), n: hm(a.restart_nostove)}) : "",
      a.stove_kwh > 0.5 ? tr("advStove", {v: nf(a.stove_kwh, 0)}) : "",
      ...Object.entries(a.zones || {}).filter(([, z]) => z.preheat && z.lead_h > 0.25).map(([n, z]) => tr("advPre", {z: n, t: hm(z.preheat), v: fmtT(z.comfort), s: hm(z.start)})),
      ...Object.entries(a.zones || {}).filter(([, z]) => z.cold).map(([n, z]) => "⚠ " + tr("advCold", {z: n, v: fmtT(z.min), t: hm(z.at)}))].filter(Boolean);
    this.$("house").hidden = !h && !adv.length;
    this.$("house").innerHTML = "";
    if (h && h.kw === false) this.$("house").innerHTML = `<b>${esc(tr("house"))}</b> · ${esc([tr("hRate", {v: nf(h.loss_k_per_h_10k, 2)}), tr("hTau", {v: r0(h.tau)})].join(" · "))}`;
    else if (h) this.$("house").innerHTML = `<b>${esc(tr("house"))}</b> · ${esc([tr("hLoss", {v: r0(h.ua)}), tr("hC", {v: nf(h.c)}), tr("hTau", {v: r0(h.tau)})].join(" · "))}<br><span class="mute">${esc(tr("hKwh", {d: r0(h.hours / 24), loss: r0(h.kwh?.loss), stove: r0(h.kwh?.stove), grid: r0(h.kwh?.grid), circuit: r0(h.kwh?.circuit), sun: r0(h.kwh?.sun)}))}</span>`;
    if (adv.length) this.$("house").innerHTML += (h ? "<br>" : "") + `<span>${esc(adv.join(" · "))}</span>`;
    if (ok && this.fail) {  // older data shown, but the last run failed: a banner, not silence
      const t = this.data?.now ? new Date(this.data.now * 1000).toLocaleString(LANG, {weekday: "short", hour: "2-digit", minute: "2-digit"}) : "?";
      this.$("house").hidden = false;
      this.$("house").innerHTML = `<span style="color:var(--error-color,#d63a3a)">⚠ ${esc(tr("stale", {t}))} · ${esc(this.fail.message || "")}</span><br>` + this.$("house").innerHTML;
    }
    this.$("chips").innerHTML = ok ? this.data.zones.map(q => {
      const f = q.fit || {}, hasTau = nz(f.tau) && !unsure(q);
      const sub = hasTau ? "τ " + nf(f.tau, 0) + " h" : f.state === "learning" && !nz(f.tau) ? tr("learn", {n: f.hours ?? 0, m: f.needed ?? 336}) : "";
      return `<button class="${unsure(q) ? "c" : ""}" aria-pressed="${q === z}" data-n="${esc(q.name)}"><span class="dot" style="background:${QC[f.quality] || ""}"></span>${esc(q.name)}${sub ? " · " + esc(sub) : ""}</button>`;
    }).join("") : "";
    this.$("chips").onclick = e => { const b = e.target.closest("button"); if (b) this.pick(b.dataset.n); };
    if (ok) { this.kpis(z); this.result(z); }
    this.draw();
  }

  kpis(z) {
    const d = this.data, ni = d.now_index, cur = dev(z, z.temp, ni), tn = z.temp[ni], q = unsure(z) ? null : z.teq?.[ni];
    const clock = i => new Date((d.start + i * d.step) * 1000).toLocaleTimeString(LANG, {hour: "2-digit", minute: "2-digit"});
    const b = backIn(z, ni), pk = peak(z, ni);
    const gap = nz(q) && nz(tn) ? q - tn : null;
    const back = b === 0 ? tr("inside") : b == null ? tr("never") : (m => (m < 60 ? m + " min" : Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0")))(Math.round(b * d.step / 60));
    this.$("kp").innerHTML = [
      [cur == null ? "–" : fmt(cur), tr("kNow", {t: clock(ni)})],
      [gap == null ? "–" : fmt(gap), gap != null && gap < 0 ? tr("kDown") : tr("kUp")],
      [back, tr("kBack")],
      [pk ? fmt(pk.v) : "–", tr("kPeak", {t: pk ? clock(pk.i) : "–"})],
    ].map(([v, l]) => `<div class="kpi"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join("");
  }
  result(z) {
    const f = z.fit || {}, lp = tr("learn", {n: f.hours ?? 0, m: f.needed ?? 336});
    let s;
    if (f.state === "unidentifiable" || (f.state === "learning" && !nz(f.tau))) s = f.state === "learning" ? lp : tr("resNone");
    else {
      const p = [];
      if (f.state === "learning") p.push(lp);
      if (unsure(z)) p.push(T[LANG].quality.C, tr("used", {n: f.hours ?? 0}));
      else {
        p.push(`τ ${nf(f.tau, 0)} h` + (nz(f.tau_fast) ? ` (τ ${tr("fastTau")} ${nf(f.tau_fast)} h)` : ""));
        p.push(tr("q") + " " + (T[LANG].quality[f.quality] || "–") + (nz(f.err24) ? `, ${tr("e24")}${f.held_out ? T[LANG].held : ""} ${nf(f.err24)} K` : ""));
        if (nz(f.hours)) p.push(tr("used", {n: f.hours}));
      }
      (f.effects || []).filter(e => Math.abs(e.k) >= 0.05).forEach(e => p.push(`${e.label} ${sg(e.k)} K/h` + (e.kind === "neighbour" ? ` (${T[LANG].nbr})` : "")));
      if (f.none?.length) p.push(tr("noEff", {l: f.none.map(e => e.label).join(", ")}));
      if (f.stove === "masked") p.push(T[LANG].masked);
      s = p.join(" · ");
    }
    this.$("res").textContent = s;
  }

  draw() {
    const d = this.data, z = this.state === "ok" && this.zone(), svg = this.$("svg");
    if (!z) return;
    const W = svg.clientWidth, H = svg.clientHeight;
    if (!W || !H) return;
    const narrow = this._narrow || W < 520, n = d.n, ni = d.now_index, t0 = d.start, span = (n - 1) * d.step;
    const evs = [...(d.events || []), ...(z.events || [])].filter(e => TYPES.includes(e.type));
    const lanes = TYPES.filter(t => evs.some(e => e.type === t)), lh = 18;
    const hq = d.heat_kw, hasQ = Array.isArray(hq) && hq.some(nz), bh = 30; // unknown-heat band under the plot
    const L = narrow ? 34 : 44, R = 12, T0 = 10 + lanes.length * lh + 6, B = 28 + (hasQ ? bh + 6 : 0), pw = W - L - R, ph = H - T0 - B;
    const x = t => L + (t - t0) / span * pw, xi = i => L + i / (n - 1) * pw;
    const cv = i => (i <= ni ? dev(z, z.temp, i) : dev(z, z.proj, i)); // curve: measured, then projected
    const q = i => (unsure(z) ? null : dev(z, z.teq, i)), up = i => (nz(z.unc?.[i]) ? dev(z, z.proj, i) + z.unc[i] : null), lw = i => (nz(z.unc?.[i]) ? dev(z, z.proj, i) - z.unc[i] : null);
    let lo = -2.5, hi = 2.5;
    for (let i = 0; i < n; i++) for (const v of [cv(i), up(i), lw(i)]) if (nz(v)) { lo = Math.min(lo, v - .8); hi = Math.max(hi, v + .8); }
    lo = Math.floor(lo); hi = Math.ceil(hi);
    const step = (hi - lo) > 10 ? 2 : 1, ys = v => T0 + (hi - Math.max(lo, Math.min(hi, v))) / (hi - lo) * ph;
    const P = (i, f) => xi(i).toFixed(1) + " " + ys(f(i)).toFixed(1);
    const line = (a, b, f) => runs(a, b, f).map(r => r.map((i, k) => (k ? "L" : "M") + P(i, f)).join("")).join("");
    const area = (a, b, top, bot) => runs(a, b, top, bot).map(r => "M" + r.map(i => P(i, top)).join("L") + "L" + r.slice().reverse().map(i => P(i, bot)).join("L") + "Z").join("");
    const band = (a, b, op) => unsure(z) ? "" : `<path d="${area(a, b, i => Math.max(cv(i), q(i)), cv)}" fill="var(--warm)" opacity="${op}"/><path d="${area(a, b, cv, i => Math.min(cv(i), q(i)))}" fill="var(--cool)" opacity="${op}"/>`;
    const txt = (a, s, o = "") => `<text ${a} font-size="12" fill="var(--mute)" ${o}>${s}</text>`;
    let s = "";
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      if (narrow && v % (2 * step)) continue;
      s += `<line x1="${L}" x2="${W - R}" y1="${ys(v)}" y2="${ys(v)}" stroke="${v ? "var(--rule)" : "var(--mute)"}" ${v ? "" : 'stroke-width="1.5"'}/>` + txt(`x="${L - 6}" y="${ys(v) + 4}" text-anchor="end"`, v ? sg(v, 0) : "0");
    }
    const sp = z.set?.[ni], zl = nz(sp) ? `${tr("set")} ${nf(sp).replace(/[.,]0$/, "")} °C` : `${tr("ref")} ${nf(z.ref).replace(/[.,]0$/, "")} °C`;
    // hour ticks aligned on local hours; midnight carries the weekday
    const hk = narrow ? 12 : 6;
    for (let t = Math.ceil(t0 / 3600) * 3600; t <= t0 + span; t += 3600) {
      const dt = new Date(t * 1000), h = dt.getHours();
      if (h % hk) continue;
      const hh = String(h).padStart(2, "0") + (LANG === "fr" ? " h" : ":00");
      s += (h === 0 ? `<line x1="${x(t)}" x2="${x(t)}" y1="${T0}" y2="${T0 + ph}" stroke="var(--rule)"/>` : "") +
        txt(`x="${x(t)}" y="${H - 8}" text-anchor="middle"`, esc(h === 0 ? dt.toLocaleDateString(LANG, {weekday: "short"}) + " " + hh : hh), h === 0 ? 'font-weight="700"' : "");
    }
    s += `<rect x="${xi(ni)}" y="${T0}" width="${xi(n - 1) - xi(ni)}" height="${ph}" fill="var(--soft)"/>`;
    s += txt(`x="${W - R}" y="${ys(0) - 6}" text-anchor="end"`, esc(zl), 'font-weight="600"');
    s += band(0, ni, .42) + band(ni, n - 1, .2);
    s += `<path d="${area(ni, n - 1, up, lw)}" fill="var(--ink)" opacity=".1"/>`;
    s += `<path d="${line(0, n - 1, q)}" fill="none" stroke="var(--mute)" stroke-width="1.2" stroke-dasharray="2 3"/>`;
    const qs = Array.from({length: n}, (_, i) => q(i)).filter(nz);
    if (qs.some(v => v > hi)) s += txt(`x="${L + 6}" y="${T0 + 14}"`, "↑ " + tr("outFrame"));
    if (qs.some(v => v < lo)) s += txt(`x="${L + 6}" y="${T0 + ph - 6}"`, "↓ " + tr("outFrame"));
    s += `<path d="${line(0, ni, cv)}" fill="none" stroke="var(--ink)" stroke-width="2.5" stroke-linejoin="round"/>`;
    s += `<path d="${line(ni, n - 1, cv)}" fill="none" stroke="var(--ink)" stroke-width="2.5" stroke-dasharray="6 5"/>`;
    const nx = xi(ni), late = nx > W * .7, cn = cv(ni);
    s += `<line x1="${nx}" x2="${nx}" y1="${T0 - 4}" y2="${T0 + ph}" stroke="var(--ink)"/>` + (nz(cn) ? `<circle cx="${nx}" cy="${ys(cn)}" r="5" fill="var(--ink)" stroke="var(--bg)" stroke-width="2"/>` : "");
    const nowT = new Date(d.now * 1000).toLocaleTimeString(LANG, {hour: "2-digit", minute: "2-digit"});
    s += `<text x="${nx + (late ? -6 : 6)}" y="${T0 + ph - 8}" text-anchor="${late ? "end" : "start"}" font-size="12" font-weight="700" fill="var(--ink)">${esc(tr("now") + " " + nowT)}</text>`;
    // event lanes: one per type, points grouped when closer than 8 px
    lanes.forEach((ty, k) => {
      const cy = 10 + k * lh + lh / 2, c = EVC[ty];
      s += `<text x="${L + 4}" y="${cy + 4}" font-size="10.5" fill="var(--mute)" stroke="var(--bg)" stroke-width="3" paint-order="stroke">${esc(T[LANG].lanes[ty])}</text>`;
      const pts = evs.filter(e => e.type === ty && e.t >= t0 && e.t <= t0 + span);
      group(pts, e => x(e.t)).forEach(g => {
        const gx = g.reduce((a, e) => a + x(e.t), 0) / g.length, fut = g.every(e => e.future), r = g.length > 1 ? 7 : g[0].on === false ? 3 : 5;
        const v = cv(Math.round((g[0].t - t0) / d.step)), ye = ys(nz(v) ? v : 0);
        s += `<line x1="${gx}" x2="${gx}" y1="${cy + r}" y2="${ye}" stroke="${c}" stroke-dasharray="1 3" opacity=".6"/>`;
        s += `<circle cx="${gx}" cy="${cy}" r="${r}" fill="${fut ? "var(--bg)" : c}" stroke="${c}" stroke-width="1.5" ${fut ? 'stroke-dasharray="2 2"' : ""}/>`;
        if (g.length > 1) s += `<text x="${gx}" y="${cy + 3.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${fut ? c : "#fff"}">${g.length}</text>`;
      });
    });
    if (hasQ) {
      const base = T0 + ph + 6 + bh, sc = Math.max(6, ...hq.filter(nz)), hy = i => (base - Math.min(hq[i], sc) / sc * bh).toFixed(1);
      const fill = (a, b, op) => runs(a, b, i => hq[i]).map(r => `<path d="M${xi(r[0])} ${base}L${r.map(i => xi(i).toFixed(1) + " " + hy(i)).join("L")}L${xi(r[r.length - 1])} ${base}Z" fill="var(--stv)" opacity="${op}"/>`).join("");
      s += `<line x1="${L}" x2="${W - R}" y1="${base}" y2="${base}" stroke="var(--rule)"/>` + fill(0, ni, .55) + fill(ni, n - 1, .25);
      let lx = -1e9; // one label per run of >= 1.5 kW, skipped when it would overlap the previous one
      runs(0, n - 1, i => (hq[i] >= 1.5 ? 1 : null)).forEach(r => {
        const pk = r.reduce((a, i) => (hq[i] > hq[a] ? i : a), r[0]);
        if (xi(pk) - lx < 90) return;
        lx = xi(pk);
        s += `<text x="${lx}" y="${base - bh + 10}" text-anchor="middle" font-size="10.5" fill="var(--ink)" stroke="var(--bg)" stroke-width="3" paint-order="stroke">${esc(tr("stoveKw", {v: nf(hq[pk])}))}</text>`;
      });
    }
    s += `<g id="hv" style="display:none"><line id="hl" y1="${T0}" y2="${T0 + ph + (hasQ ? bh + 6 : 0)}" stroke="var(--mute)"/><circle id="hc" r="4" fill="var(--bg)" stroke="var(--ink)" stroke-width="2"/></g>`;
    svg.innerHTML = s;
    this.geo = {L, pw, n, ys, xi, cv, ni, evs};
  }

  hover(e) {
    const g = this.geo, z = this.zone(), d = this.data;
    if (!g || !z) return;
    const r = this.$("svg").getBoundingClientRect(), px = e.clientX - r.left;
    const i = Math.max(0, Math.min(g.n - 1, Math.round((px - g.L) / g.pw * (g.n - 1))));
    const t = d.start + i * d.step, fut = i > g.ni, c = g.cv(i), ab = fut ? z.proj[i] : z.temp[i];
    this.$("hv").style.display = ""; this.$("hl").setAttribute("x1", g.xi(i)); this.$("hl").setAttribute("x2", g.xi(i));
    this.$("hc").setAttribute("cx", g.xi(i)); this.$("hc").setAttribute("cy", g.ys(nz(c) ? c : 0));
    const row = (l, v) => `<br>${esc(l)} : <b>${v}</b>`, rf = refAt(z, i), qv = unsure(z) ? null : dev(z, z.teq, i);
    const when = new Date(t * 1000).toLocaleString(LANG, {weekday: "short", hour: "2-digit", minute: "2-digit"});
    const evl = g.evs.filter(v => Math.abs(v.t - t) <= 1800 && v.label).map(v => esc(v.label)).join(", ");
    let h = `<b>${esc(when)}</b>${fut ? " · " + tr("proj") : ""}`;
    if (nz(c)) h += row(tr("dev"), fmt(c) + (nz(ab) ? ` (${nf(ab)} °C)` : ""));
    h += row(nz(z.set?.[i]) ? tr("set") : tr("ref"), nf(rf) + " °C");
    if (nz(qv)) h += row(tr("eq"), fmt(qv));
    if (nz(d.out?.[i])) h += row(tr("out"), nf(d.out[i]) + " °C");
    if (nz(d.heat_kw?.[i])) h += `<br>${esc(tr("heatKw", {v: nf(d.heat_kw[i])}))}`;
    if (nz(z.heat?.[i])) h += row(tr("heat"), Math.round(z.heat[i] * 100) + " %");
    if (fut && nz(z.unc?.[i])) h += row(tr("unc"), "±" + nf(z.unc[i]) + " K");
    if (evl) h += `<br><span style="color:var(--mute)">${evl}</span>`;
    const tip = this.$("tip"); tip.innerHTML = h;
    tip.style.left = (px + 14 + tip.offsetWidth > r.width ? px - 14 - tip.offsetWidth : px + 14) + "px";
    tip.style.top = Math.max(4, e.clientY - r.top - tip.offsetHeight - 10) + "px"; tip.style.opacity = 1;
  }
  unhover() { this.$("tip").style.opacity = 0; const h = this.$("hv"); if (h) h.style.display = "none"; }
}
if (!customElements.get("house-inertia-panel")) customElements.define("house-inertia-panel", HouseInertiaPanel);  // an open tab can load a new version over the old one
