/* House inertia: setup assistant, a full page of the panel. Left: step rail. Centre: the question. Right: live preview.
 * Talks to the backend with hass.callWS({type: "house_inertia/wizard/..."}), see docs/dev/wizard-api.md. No dependencies. */
const T = {
  en: {
    stepOf: "Step {n} of {m}", back: "Back", next: "Next", analyse: "▶ Analyse", finish: "Finish", saving: "Saving…", loading: "Loading…",
    err: "Something went wrong: {e}", retry: "Retry", why: "Why?", title: "Setup assistant",
    names: ["Energies", "Rooms", "Heating", "Energy per mode", "Tank", "Analysis", "Reliability", "Schedule", "Presets", "Sun", "Burner and price", "Done"],
    nrg: {wood: "Wood", elec: "Electricity", oil: "Oil", gas: "Gas", solar: "Solar"},
    emi: {rad: "Water radiators", floor: "Underfloor heating", duct: "Ducted", split: "Split / A/C", erad: "Electric radiators", fire: "Stove / insert"},
    kinds: {living: "Living rooms", bedroom: "Bedrooms", office: "Office", bath: "Bathrooms", off: "Not heated"},
    kindsHelp: {living: "heated mostly by day", bedroom: "mostly evening and night", office: "during work hours", bath: "morning and evening", off: "ignored"},
    q0: "Which energies heat your house?", h0: "Tap all the ones you use. I pre-selected what I found in Home Assistant.", found: "found: {l}",
    q1: "What is each room for?", h1: "Drag each room into its category. The use tells when to heat it; a room that is not heated is ignored. On a phone: tap a room, then tap the category.", dragRoom: "drag a room here",
    q2: "How is each room heated?", h2: "Drag each heating mode onto the rooms it heats; a room can have several. On a phone: tap, then tap the room.", dropHere: "drop here what heats this room",
    q3: "Which energy does each mode run on?", h3: "For each mode, the energy that heats day to day is main; the others are backup. The sun's priority is set later.", fedBy: "Fed by:", main: "Main", backup: "Backup",
    tipMain: "Heats every day: this is the one the control drives.", tipBackup: "Tops up from time to time: I work out what it saves.",
    q4: "How much energy does your tank store?", h4: "I found a buffer tank: these two numbers turn its degrees into kWh.", burnerPower: "Burner power", burnerHelp: "On the boiler's plate.", tankVol: "Tank volume", tankHelp: "On the tank's label.",
    whyBuf: "To count energy in kWh, not just degrees.", boiler: "Boiler", tank: "Tank", radiators: "Radiators", perDeg: "1 °C of tank = 1.16 kWh",
    q5: "Analysis", a5: "I look at the last <b>10 days</b> and test each mode on the rooms where you put it.", working: "Working: {w}", wHist: "📖 history", wMin: "1 to 3 minutes", anErr: "The analysis failed: {e}",
    q6: "Which rooms can we count on?", h6: "Hover a badge to see why. Where I hesitated between thermometers, you can change.", thermo: "Thermometer", recommended: "recommended",
    whyInertia: "A room follows the heating with a delay. I measure that delay to predict its temperature.",
    qLearn: "learning", qA: "reliable", qB: "fair", qC: "not reliable yet",
    resTau: "responds in {t} h", resErr: "error {e} °C", resNone: "not identifiable yet", resLearn: "{n}/{m} h of data so far; it improves on its own.", resNoneTip: "The data cannot yet support a model for this room. If its only probe is on a radiator, add a thermometer in the room.", resOk: "{n} h of data, error at 24 h {e} °C.", resFair: "Usable, still improving: {n}/{m} h of data.",
    resRad: "probe on the radiator head", resRadTip: "Its only probe is on the radiator head: it measures the radiator, not the room. → Add a thermometer away from the radiator.", resLittle: "little useful data", resLittleTip: "The probe is fine, but little useful data yet ({n}/{m} h): the room barely changed temperature. It improves on its own.",
    resSoon: "{n}/{m} h of data. Already ±{e} °C: reliable in ~{d} days.", stoveEff: "the stove warms it +{v} K/h", radN: "Radiators ({n})",
    stoveSeen: "🔥 {h} h of stove spotted over 10 days, with no sensor: I recognise them in the data.",
    probeNote: "A thermometer at 1.5 m, away from radiator, window and sun, tells the room's temperature.",
    q7: "When do you want to be warm?", h7: "Tell me when the house should be warm. I guessed hours from your meter: correct them if needed.",
    histT: "Activity guessed from your meter ({e})", mk: "Create the “House heating” schedule", mkHelp: "I found none in Home Assistant. I create it for you; you can edit it afterwards.",
    meterTxt: "📈 <b>Guessed from your meter</b> ({e}, 21 days): the bars show how much the house's electricity moves each hour (hobs, kettle, lights…). The coloured band is the proposed range.",
    weekdays: "Weekdays", weekend: "Weekends", tonight: "Tonight: the heating goes back to comfort at {t} to be warm at {w}.",
    cold: "Cold threshold", coldHelp: "Below this temperature in a heated room, you are warned.", empty: "When the house is empty", noAlarm: "No alarm", alarmHelp: "Alarm armed: every thermostat goes to “Away”, and returns to comfort before you are back.",
    whyNight: "The house cools slowly: I go back to comfort just in time instead of heating all night.", wakeLbl: "wake {t}", riseLbl: "rise {t}", coldLbl: "cold threshold {c} °C", noCtl: "no control",
    q8: "How do I drive the house?", h8: "I switch your thermostats' presets according to the situation. Your settings stay yours.",
    pilotTitle: "I drive with presets", pilotHelp: "Your thermostats already have presets with their temperatures. I touch no setpoint: I only change preset, depending on the situation. Check the match I found.",
    sit: {comfort: "Comfort", reduced: "Reduced", away: "Away", vacation: "Vacation"}, sitHelp: {comfort: "active range", reduced: "night, off range", away: "alarm armed", vacation: "several days"},
    situation: "Situation", drive: "What I drive", pilotNote: "💡 The <b>circulator</b> and the <b>valves</b> stay decided by the heating system and the radiator heads: they react to the preset. I touch neither the heating curves nor the flow temperatures.",
    guards: "<b>Safeguards:</b> a preset picked by hand pauses the control for 2 h, and the “Control” switch stops everything and hands control back.",
    q9: "Should the sun come first?", sunTitle: "Solar thermal comes first", sunHelp: "Your boiler is slaved to solar: the collectors charge the buffer tank, and the burner is only a backup. I found the collectors.",
    sunStat: "<b>{n} days out of {m}</b> the collectors went above {t} °C (up to {x} °C on {d}).", sunChart: "Maximum collector temperature per day (orange: above {t} °C, the sun is charging the tank).",
    sunChk: "Let the sun heat before the burner", sunWhy: "<b>Sunny day forecast:</b> I stay in “reduced” in the morning while the house holds, so the burner does not start just before the sun charges the tank, then I go to comfort when the collectors work. <b>Grey day:</b> I go to comfort earlier, and use the stove or the already hot tank before the burner.",
    q10: "Protect the burner and put a price on it", h10: "What I protect, and the energy price to count in euros.", burnTitle: "Protect the burner",
    burnHelp: "A burner that starts and stops after 10 minutes pollutes more (fumes, gases) and wears out. Over your last {d} days:",
    burnStat: "<b>{s} starts</b> · median run <b>{m} min</b> · <b style=\"color:var(--warm)\">{x} runs of {t} min or less</b>", burnChart: "Each bar is one burner run (orange: {t} min or less).",
    burnChk: "Avoid short cycles", minOn: "Minimum run", minOff: "Minimum off", min: "min",
    burnNote: "I do not command the burner: the heating system decides. I act on its triggers. No “reduced” preset while the burner has run for less than the minimum run. No new heat demand right after a stop: I let the tank and the stove finish.",
    price: "Energy price of the circuit", priceHelp: "To turn kWh into euros. Editable later.", pu: {eur_l_oil: "€ / L of oil", eur_kwh: "€ / kWh", eur_kg_pellets: "€ / kg of pellets"},
    q11: "All set", h11: "The control is ready. Here is what I expect, promising nothing: I will measure it every night.",
    saved: "Savings achieved", savedUnit: "kWh since activation", savedHelp: "The counter starts tonight. Each night I compare with what the previous programme would have used, and you see the result day by day in the Inertia panel. It can also stay at zero on mild days.",
    replay: "Your last 10 days, replayed in the model", before: "Before", after: "After", replayTxt: "Rather <b>between {a} and {b} %</b> less night heating, and a few fewer short burner starts.",
    replayNote: "It is an estimate, not a guarantee: it depends on the weather, the sun and your habits, and a margin of error of several points is normal. I only count it if the wake-up temperature stays the same.", wakeLost: "⚠ In the replay the wake-up temperature would not be held: I would not count it.",
    created: "✅ Created: {l}. You can stop everything with one switch.", cSched: "“House heating” schedule", cCtl: "control of {n} thermostats", cSw: "“Control” switch", cCold: "cold alert", cPanel: "Inertia panel",
    sumRooms: "Your house", noRoom: "no heating mode yet", energies: "Energies", tankLive: "{kw} kW · {l} L",
  },
  fr: {
    stepOf: "Étape {n} sur {m}", back: "Retour", next: "Suivant", analyse: "▶ Analyser", finish: "Terminer", saving: "Enregistrement…", loading: "Chargement…",
    err: "Une erreur est survenue : {e}", retry: "Réessayer", why: "Pourquoi ?", title: "Assistant de configuration",
    names: ["Énergies", "Pièces", "Chauffage", "Énergie par mode", "Ballon", "Analyse", "Fiabilité", "Horaires", "Presets", "Soleil", "Brûleur et prix", "Terminé"],
    nrg: {wood: "Bois", elec: "Électricité", oil: "Fioul", gas: "Gaz", solar: "Solaire"},
    emi: {rad: "Radiateurs à eau", floor: "Plancher chauffant", duct: "Gainable", split: "Split / clim", erad: "Radiateurs électriques", fire: "Poêle / insert"},
    kinds: {living: "Pièces à vivre", bedroom: "Chambres", office: "Bureau", bath: "Salles de bain", off: "Non chauffées"},
    kindsHelp: {living: "chauffées surtout le jour", bedroom: "surtout le soir et la nuit", office: "aux heures de travail", bath: "le matin et le soir", off: "ignorées"},
    q0: "Avec quelles énergies chauffes-tu ta maison ?", h0: "Touche toutes celles que tu utilises. J'ai pré-sélectionné ce que j'ai trouvé dans HA.", found: "trouvé : {l}",
    q1: "À quoi sert chaque pièce ?", h1: "Glisse chaque pièce dans sa catégorie. L'usage dit quand la chauffer ; une pièce non chauffée est ignorée. Sur téléphone : touche une pièce, puis la catégorie.", dragRoom: "glisse une pièce ici",
    q2: "Comment chaque pièce est-elle chauffée ?", h2: "Glisse chaque mode de chauffage sur les pièces qu'il chauffe ; une pièce peut en avoir plusieurs. Sur téléphone : touche, puis touche la pièce.", dropHere: "glisse ici ce qui chauffe cette pièce",
    q3: "Avec quelle énergie fonctionne chaque mode ?", h3: "Pour chaque mode, l'énergie qui chauffe au quotidien est principale ; les autres sont en appoint. La priorité au soleil se règle plus loin.", fedBy: "Alimenté par :", main: "Principal", backup: "Appoint",
    tipMain: "Chauffe tous les jours : c'est lui que la relance pilote.", tipBackup: "Complète de temps en temps : je calcule ce qu'il fait économiser.",
    q4: "Combien d'énergie ton ballon stocke-t-il ?", h4: "J'ai trouvé un ballon tampon : ces deux chiffres transforment ses degrés en kWh.", burnerPower: "Puissance du brûleur", burnerHelp: "Sur la plaque de la chaudière.", tankVol: "Volume du ballon", tankHelp: "Sur l'étiquette du ballon.",
    whyBuf: "Pour compter l'énergie en kWh, pas seulement en degrés.", boiler: "Chaudière", tank: "Ballon", radiators: "Radiateurs", perDeg: "1 °C de ballon = 1,16 kWh",
    q5: "Analyse", a5: "Je regarde les <b>10 derniers jours</b> et je teste chaque mode sur les pièces où tu l'as mis.", working: "En cours : {w}", wHist: "📖 historique", wMin: "1 à 3 minutes", anErr: "L'analyse a échoué : {e}",
    q6: "Sur quelles pièces peut-on compter ?", h6: "Survole une étiquette pour savoir pourquoi. Là où j'ai hésité entre plusieurs thermomètres, tu peux changer.", thermo: "Thermomètre", recommended: "recommandé",
    whyInertia: "Une pièce suit le chauffage avec retard. Je mesure ce retard pour prévoir sa température.",
    qLearn: "en apprentissage", qA: "fiable", qB: "moyenne", qC: "pas encore fiable",
    resTau: "réagit en {t} h", resErr: "erreur {e} °C", resNone: "pas encore identifiable", resLearn: "{n}/{m} h de données pour l'instant ; ça s'améliore tout seul.", resNoneTip: "Les données ne permettent pas encore de caler un modèle pour cette pièce. Si sa seule sonde est sur un radiateur, ajoute un thermomètre dans la pièce.", resOk: "{n} h de données, erreur à 24 h {e} °C.", resFair: "Utilisable, s'améliore encore : {n}/{m} h de données.",
    resRad: "sonde sur la tête du radiateur", resRadTip: "Sa seule sonde est sur la tête du radiateur : elle mesure le radiateur, pas la pièce. → Ajoute un thermomètre loin du radiateur.", resLittle: "peu de données utiles", resLittleTip: "La sonde est bonne, mais peu de données utiles pour l'instant ({n}/{m} h) : la pièce a peu changé de température. Ça s'améliore tout seul.",
    resSoon: "{n}/{m} h de données. Déjà ±{e} °C : fiable dans ~{d} jours.", stoveEff: "le poêle la chauffe de +{v} K/h", radN: "Radiateurs ({n})",
    stoveSeen: "🔥 {h} h de poêle repérées sur 10 jours, sans capteur : je les reconnais dans les données.",
    probeNote: "Un thermomètre à 1,5 m, loin du radiateur, de la fenêtre et du soleil, donne la vraie température de la pièce.",
    q7: "Quand veux-tu avoir chaud ?", h7: "Dis-moi quand la maison doit être chaude. J'ai deviné des horaires d'après ton compteur : corrige-les si besoin.",
    histT: "Activité devinée d'après ton compteur ({e})", mk: "Créer le planning « Chauffage maison »", mkHelp: "Je n'en ai pas trouvé dans HA. Je le crée pour toi (Paramètres → Aides), tu pourras le modifier ensuite.",
    meterTxt: "📈 <b>Devinés d'après ton compteur</b> ({e}, 21 jours) : les barres montrent combien l'électricité de la maison bouge à chaque heure (plaques, bouilloire, lumières…). La bande colorée est la plage proposée.",
    weekdays: "Semaine", weekend: "Week-end", tonight: "Ce soir : le chauffage repasse en confort à {t} pour être au chaud à {w}.",
    cold: "Seuil de froid", coldHelp: "Sous cette température dans une pièce chauffée, tu es prévenu.", empty: "Quand la maison est vide", noAlarm: "Aucune alarme", alarmHelp: "Alarme armée : tous les thermostats passent en « Absent », et reviennent en confort avant ton retour.",
    whyNight: "La maison se refroidit lentement : je repasse en confort juste à temps au lieu de chauffer toute la nuit.", wakeLbl: "lever {t}", riseLbl: "relance {t}", coldLbl: "seuil de froid {c} °C", noCtl: "sans pilotage",
    q8: "Comment je pilote la maison ?", h8: "Je change les presets de tes thermostats selon la situation. Tes réglages restent les tiens.",
    pilotTitle: "Je pilote avec les presets", pilotHelp: "Tes thermostats ont déjà des presets avec leurs températures. Je ne touche à aucune consigne : je change seulement de preset, selon la situation. Vérifie la correspondance trouvée.",
    sit: {comfort: "Confort", reduced: "Réduit", away: "Absent", vacation: "Vacances"}, sitHelp: {comfort: "plage active", reduced: "nuit, hors plage", away: "alarme armée", vacation: "plusieurs jours"},
    situation: "Situation", drive: "Ce que je pilote", pilotNote: "💡 Le <b>circulateur</b> et les <b>vannes</b> restent décidés par le chauffage et les têtes de radiateur : ils réagissent au preset. Je ne touche ni aux courbes de chauffe ni aux départs.",
    guards: "<b>Garde-fous :</b> un preset choisi à la main met le pilotage en pause 2 h, et l'interrupteur « Pilotage » coupe tout et rend la main.",
    q9: "Le soleil doit-il passer en premier ?", sunTitle: "Le soleil thermique passe en premier", sunHelp: "Ta chaudière est asservie au solaire : les capteurs chargent le ballon tampon, et le brûleur n'est qu'un appoint. J'ai trouvé les capteurs.",
    sunStat: "<b>{n} jours sur {m}</b> les capteurs ont dépassé {t} °C (jusqu'à {x} °C le {d}).", sunChart: "Température maximale des capteurs, par jour (orange : au-dessus de {t} °C, le soleil charge le ballon).",
    sunChk: "Laisser le soleil chauffer avant le brûleur", sunWhy: "<b>Jour de soleil prévu :</b> je reste en « réduit » le matin tant que la maison tient, pour que le brûleur ne parte pas juste avant que le soleil charge le ballon, puis je passe en confort quand les capteurs travaillent. <b>Jour gris :</b> je passe en confort plus tôt, et j'utilise le poêle ou le ballon déjà chaud avant le brûleur.",
    q10: "Protéger le brûleur et chiffrer", h10: "Ce que je protège, et le prix de l'énergie pour compter en euros.", burnTitle: "Protéger le brûleur",
    burnHelp: "Un brûleur qui démarre puis s'arrête au bout de 10 minutes pollue plus (fumées, gaz) et s'use. Sur tes {d} derniers jours :",
    burnStat: "<b>{s} démarrages</b> · durée médiane <b>{m} min</b> · <b style=\"color:var(--warm)\">{x} cycles de {t} min ou moins</b>", burnChart: "Chaque barre est un fonctionnement du brûleur (orange : {t} min ou moins).",
    burnChk: "Éviter les cycles courts", minOn: "Marche minimale", minOff: "Arrêt minimal", min: "min",
    burnNote: "Je ne commande pas le brûleur : le chauffage décide. J'agis sur ses déclencheurs. Pas de preset « réduit » tant que le brûleur tourne depuis moins de la marche minimale. Pas de nouvelle demande de chaud juste après un arrêt : je laisse le ballon et le poêle finir.",
    price: "Prix de l'énergie du circuit", priceHelp: "Pour passer des kWh aux euros. Modifiable plus tard.", pu: {eur_l_oil: "€ / L de fioul", eur_kwh: "€ / kWh", eur_kg_pellets: "€ / kg de granulés"},
    q11: "C'est prêt", h11: "Le pilotage est prêt. Voici ce que j'en attends, sans rien promettre : je le mesurerai chaque nuit.",
    saved: "Économie réalisée", savedUnit: "kWh depuis l'activation", savedHelp: "Le compteur démarre ce soir. Chaque nuit, je compare à ce que le programme d'avant aurait consommé, et tu vois le résultat jour après jour dans le panneau Inertie. Il peut aussi rester à zéro les jours doux.",
    replay: "Sur tes 10 derniers jours, rejoués dans le modèle", before: "Avant", after: "Après", replayTxt: "Plutôt <b>entre {a} et {b} %</b> en moins sur le chauffage de nuit, et quelques démarrages courts du brûleur en moins.",
    replayNote: "C'est une estimation, pas une garantie : elle dépend de la météo, du soleil et de vos habitudes, et une marge d'erreur de plusieurs points est normale. Je ne la compte que si la température au lever reste la même.", wakeLost: "⚠ Dans le rejeu, la température au lever ne serait pas tenue : je ne la compterais pas.",
    created: "✅ Créé : {l}. Tu peux tout couper d'un interrupteur.", cSched: "planning « Chauffage maison »", cCtl: "pilotage de {n} thermostats", cSw: "interrupteur « Pilotage »", cCold: "alerte froid", cPanel: "panneau Inertie",
    sumRooms: "Ta maison", noRoom: "aucun mode de chauffage", energies: "Énergies", tankLive: "{kw} kW · {l} L",
  },
};
const NRG = [["wood", "🪵"], ["elec", "⚡"], ["oil", "🛢"], ["gas", "🔥"], ["solar", "☀️"]];
const EMI = [["rad", "♨️", 1], ["floor", "▦", 1], ["duct", "🌬", 1], ["split", "❄️", 0], ["erad", "⚡", 0], ["fire", "🔥", 0]]; // 1 = water / air circuit
const EMI_NRG = {rad: ["wood", "oil", "gas", "solar", "elec"], floor: ["wood", "oil", "gas", "solar", "elec"], duct: ["elec", "gas"], split: ["elec"], erad: ["elec"], fire: ["wood", "gas"]};
const KINDS = [["living", "🛋"], ["bedroom", "🛏"], ["office", "💻"], ["bath", "🛁"], ["off", "🚫"]];
const SIT = ["comfort", "reduced", "away", "vacation"];
const SITI = {comfort: "🔥", reduced: "🌙", away: "🔒", vacation: "🏖"};
const STEPS = ["energies", "kinds", "serve", "feed", "buffer", "analysis", "results", "schedule", "presets", "solar", "burner", "done"];
const PKW = [["kW", 1], ["W", .001], ["kcal/h", .001163], ["BTU/h", .000293]], VL = [["L", 1], ["m³", 1000], ["gal", 3.785]];
const PRICE = {eur_l_oil: 1.05, eur_kwh: 0.25, eur_kg_pellets: 0.4};
const KEY = "hi_wizard";

const CSS = `
:host{display:block;min-height:100%;background:var(--primary-background-color,#f6f4ef);color:var(--primary-text-color,#16181d);font:14px/1.5 var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif);
--bg:var(--card-background-color,#fff);--ink:var(--primary-text-color,#16181d);--mute:var(--secondary-text-color,#5d6470);--rule:var(--divider-color,#e4e6ea);--soft:var(--secondary-background-color,#f4f5f7);
--pri:var(--primary-color,#03a9f4);--tint:color-mix(in srgb,var(--pri) 11%,transparent);--warm:#e8590c;--cool:#1c6fd1;--ok:#2b8a3e;--mid:#8a6200;--sun:#f59f00}
:host([dark]){--warm:#ff8a3d;--cool:#5aa5ff;--ok:#5fc27a;--mid:#e0b04a}
*{box-sizing:border-box;min-width:0}
.wiz{display:grid;grid-template-columns:220px minmax(0,1fr) minmax(300px,420px);gap:24px;max-width:1500px;margin:0 auto;padding:20px;align-items:start}
.wiz.an{grid-template-columns:220px minmax(0,1fr)}.wiz.an .prev{display:none}
.rail{position:sticky;top:12px}.rail h3{margin:0 0 10px;font-size:15px;font-weight:600}
.rail ol{list-style:none;margin:0;padding:0}.rail li{display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:10px;color:var(--mute)}
.rail li i{flex:none;width:22px;height:22px;border-radius:50%;border:1.5px solid var(--rule);display:grid;place-items:center;font:600 11px/1 inherit;font-style:normal}
.rail li.done{color:var(--ink)}.rail li.done:not(.ro){cursor:pointer}.rail li.done:not(.ro):hover{background:var(--soft)}.rail li.done i{background:var(--ok);border-color:var(--ok);color:#fff}
.rail li.cur{color:var(--ink);font-weight:600;background:var(--tint)}.rail li.cur i{border-color:var(--pri);background:var(--pri);color:#fff}
.rail li.skip{opacity:.5;text-decoration:line-through}.rail li.skip i{border-style:dashed}
.main{background:var(--bg);border:1px solid var(--rule);border-radius:16px;padding:22px 26px;min-height:420px}
.stepno{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.04em}
h1{font-size:24px;line-height:1.2;margin:2px 0 6px;font-weight:600}.lead{margin:0 0 14px;color:var(--mute);max-width:70ch}
p{margin:0 0 10px}.help{font-size:12.5px;color:var(--mute);margin:2px 0 12px}
.prev{display:flex;flex-direction:column;gap:14px;position:sticky;top:12px}
.why,.pc{background:var(--bg);border:1px solid var(--rule);border-radius:16px;padding:14px 16px}.why>b,.pc>b{display:block;margin-bottom:4px}
.why svg,.pc svg{width:100%;height:auto;display:block;margin:6px 0 2px}.why span{color:var(--mute);font-size:13px}
.foot{display:flex;justify-content:space-between;margin-top:22px;padding-top:14px;border-top:1px solid var(--rule)}
button{font:inherit;font-weight:500;border:0;border-radius:999px;padding:10px 22px;cursor:pointer;color:var(--ink);background:transparent}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--pri);outline-offset:2px}
.prim{background:var(--pri);color:#fff}.prim.go{background:var(--ok)}.sec{color:var(--pri)}button[disabled]{opacity:.5;cursor:default}
select,input[type=number],input[type=time],input[type=text]{font:inherit;font-size:13.5px;border:1px solid var(--rule);border-radius:8px;background:var(--bg);color:var(--ink);padding:3px 6px}
input[type=checkbox]{width:18px;height:18px;accent-color:var(--pri);flex:none}
.big{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px;margin:8px 0}
.nrg{display:flex;flex-direction:column;align-items:center;gap:4px;padding:16px 8px;border-radius:16px;font-size:15px;background:var(--bg);border:1px solid var(--rule)}
.nrg span{font-size:32px}.nrg small{font-size:11px;opacity:.75}.nrg.on{background:var(--pri);border-color:var(--pri);color:#fff}
.lanes{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:10px}
.lane,.drop{border:1.5px dashed var(--rule);border-radius:14px;padding:8px 10px;min-height:56px}.lane.ov,.drop.ov{border-color:var(--pri);background:var(--tint)}.lane.off{opacity:.7}
.lane h5{margin:0 0 6px;font-size:13.5px}.lane h5 small{color:var(--mute);font-weight:400;margin-left:6px}.cards,.dc{display:flex;flex-wrap:wrap;gap:6px}
.card,.ch{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:10px;background:var(--bg);border:1px solid var(--rule);cursor:grab;user-select:none;font-size:13.5px}
.card small{color:var(--mute)}.ch{border-radius:999px;border-color:var(--pri);padding:5px 10px;font-size:13px}.dc .ch{background:var(--tint)}.ch b{cursor:pointer;color:var(--mute)}
.card.pk,.ch.pk{outline:2px solid var(--pri)}.ph{color:var(--mute);font-size:12.5px;font-style:italic}
.pal{display:flex;flex-wrap:wrap;gap:8px;position:sticky;top:0;background:var(--bg);padding:8px 0 10px;z-index:3;border-bottom:1px solid var(--rule);margin-bottom:10px}
.drop{display:flex;gap:12px;align-items:center;margin:0 0 8px}.dn{width:150px;flex:none;font-weight:500}.dn small{display:block;color:var(--mute);font-weight:400}.dc{flex:1}
.fd{border:1px solid var(--pri);background:var(--tint);border-radius:14px;padding:10px 12px;margin:0 0 8px}.fd h4{margin:0 0 6px;font-size:14.5px}
.fr{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:4px 0}.fr small{color:var(--mute)}.fe{min-width:130px;font-size:13px}
.rc{padding:3px 10px;font-size:12.5px;background:var(--bg);border:1px solid var(--rule);color:var(--mute)}.rc.on{background:var(--pri);border-color:var(--pri);color:#fff}
.seg{display:inline-flex;border:1px solid var(--rule);border-radius:999px}.seg button{border-radius:0;padding:3px 10px;font-size:12px;background:var(--bg);color:var(--mute)}
.seg button:first-child{border-radius:999px 0 0 999px}.seg button:last-child{border-radius:0 999px 999px 0}.seg button.on{background:var(--pri);color:#fff}
[data-tip]{position:relative}[data-tip]:hover::after,[data-tip]:focus::after{content:attr(data-tip);position:absolute;right:0;top:calc(100% + 6px);width:250px;white-space:normal;text-align:left;background:#1c1c1c;color:#fff;font-size:12.5px;font-weight:400;line-height:1.45;padding:8px 10px;border-radius:8px;z-index:9;box-shadow:0 4px 14px rgb(0 0 0/.25)}
.f{display:block;background:var(--soft);border-radius:6px 6px 0 0;border-bottom:1px solid var(--mute);padding:8px 14px;margin:0 0 4px}.f label{display:block;font-size:12px;color:var(--mute)}
.f .u{display:flex;gap:8px;align-items:center}.f input{border:0;background:transparent;font-size:16px;width:100%;outline:0;padding:0;color:var(--ink)}.f .u input{flex:1}
.card2{border:1px solid var(--pri);background:var(--tint);border-radius:14px;padding:12px 14px;margin:6px 0 14px}.card2>b{font-size:15px}
.chk{display:flex;gap:8px;align-items:center;font-size:15px}.wk{display:flex;gap:8px;align-items:center;margin:4px 0}.wk span{width:96px}.wk input[type=number]{width:70px}
.res{border-bottom:1px solid var(--rule);padding:9px 2px}.res:last-child{border:0}.res .top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.res small{display:block;color:var(--mute)}.res select{margin-top:6px;max-width:100%}
.badge{font-size:12px;padding:2px 8px;border-radius:999px;white-space:nowrap;cursor:help;flex:none}.b-A{background:color-mix(in srgb,var(--ok) 18%,transparent);color:var(--ok)}.b-B{background:color-mix(in srgb,#e0a100 22%,transparent);color:var(--mid)}.b-C{background:var(--soft);color:var(--mute)}
.info{font-size:13px;color:var(--mute);margin:10px 0 0}
.pm{width:100%;min-width:480px;border-collapse:collapse;font-size:13px}.pm th{text-align:left;color:var(--mute);font-weight:500;padding:2px 6px;vertical-align:bottom}.pm td{padding:4px 6px;border-top:1px solid var(--rule);white-space:nowrap}.pm td small{display:block;color:var(--mute)}.pm select{width:auto;padding:2px}
.tw{overflow-x:auto}.grp{font-weight:700;margin:14px 0 6px}.prow{display:flex;align-items:center;padding:5px 0;border-bottom:1px solid var(--rule)}.prow:last-of-type{border:0}.prow label{display:flex;gap:8px;align-items:center}.prow small{color:var(--mute);margin-left:4px}
.an-box{text-align:center;padding:30px 0 10px}.an-box ul{list-style:none;margin:16px auto 0;padding:0;max-width:300px;text-align:left}.an-box li{padding:2px 0;color:var(--mute)}.an-box li.ok{color:var(--ink)}
.big2{font-size:44px;font-weight:700;color:var(--ok);line-height:1.1}.big2 small{font-size:15px;font-weight:400;color:var(--mute)}
.bars{display:flex;align-items:center;gap:8px;margin:6px 0}.bars span{width:52px;color:var(--mute)}.bars i{display:block;flex:none;height:14px;border-radius:7px}.bars em{font-style:normal;font-size:12.5px;color:var(--mute);white-space:nowrap}
.sum .rr{display:flex;gap:8px;align-items:baseline;padding:4px 0;border-bottom:1px solid var(--rule)}.sum .rr:last-child{border:0}.sum .rr span:first-child{flex:1}.sum small{color:var(--mute)}
.msg{padding:30px;text-align:center;color:var(--mute)}
@media(max-width:1100px){.wiz{grid-template-columns:180px minmax(0,1fr) minmax(260px,340px)}}
@media(max-width:900px){.wiz,.wiz.an{grid-template-columns:minmax(0,1fr);padding:10px}.rail{position:static}.rail h3{display:none}.rail ol{display:flex;gap:4px;overflow-x:auto}
 .rail li{padding:4px}.rail li span{display:none}.rail li.cur span{display:inline}.prev{position:static}.main{padding:16px}.drop{flex-wrap:wrap}.dn{width:100%}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
[hidden]{display:none!important}`;

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const hm = h => { const m = Math.round(((h % 24) + 24) % 24 * 60); return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
const toH = s => { const [h, m] = String(s || "0:0").split(":"); return (+h || 0) + (+m || 0) / 60; };
const clone = o => JSON.parse(JSON.stringify(o));
const sx = (x, y, s, c = "ink", extra = "") => `<text x="${x}" y="${y}" font-size="13" style="fill:var(--${c})" font-family="inherit" ${extra}>${s}</text>`;

class HouseInertiaWizard extends HTMLElement {
  constructor() {
    super();
    this.sr = this.attachShadow({mode: "open"});
    this.sr.innerHTML = `<style>${CSS}</style><div class="wiz" id="w"><nav class="rail" id="rail"></nav><section class="main" id="main"></section><aside class="prev" id="prev"></aside></div>`;
    this.$ = id => this.sr.getElementById(id);
    this.L = "en"; this.state = "loading"; this.k = 0; this.picked = null; this.ui = {};
    const m = this.$("main");
    m.addEventListener("click", e => this.onClick(e));
    m.addEventListener("input", e => this.onInput(e, false));
    m.addEventListener("change", e => this.onInput(e, true));
    m.addEventListener("dragstart", e => { const c = e.target.closest("[data-dd]"); if (c) e.dataTransfer.setData("text", c.dataset.id + "|" + (c.dataset.from || "")); });
    m.addEventListener("dragover", e => { const d = e.target.closest("[data-to]"); if (d) { e.preventDefault(); d.classList.add("ov"); } });
    m.addEventListener("dragleave", e => { const d = e.target.closest("[data-to]"); if (d) d.classList.remove("ov"); });
    m.addEventListener("drop", e => { const d = e.target.closest("[data-to]"); if (!d) return; e.preventDefault(); const [id, from] = e.dataTransfer.getData("text").split("|"); this.drop(id, from, d.dataset.to); });
    this.$("rail").addEventListener("click", e => { const li = e.target.closest("li.done:not(.ro)"); if (li) this.jump(+li.dataset.i); });
  }
  tr(k, o) { const v = T[this.L][k]; return typeof v !== "string" || !o ? v : v.replace(/\{(\w+)\}/g, (_, a) => (o && o[a] != null ? o[a] : "")); }
  nf(v, d = 1) { const s = Number(v).toFixed(d); return this.L === "fr" ? s.replace(".", ",") : s; }
  set hass(h) {
    this._hass = h; this.toggleAttribute("dark", !!h.themes?.darkMode);
    const lang = (h.locale?.language || h.language || "en").startsWith("fr") ? "fr" : "en";
    if (lang !== this.L) { this.L = lang; if (this.d) this.draw(); }
    if (!this._started) { this._started = true; this.load(); }
  }
  disconnectedCallback() { this.stopAn(); }
  ws(t, o = {}) { return this._hass.callWS({type: "house_inertia/wizard/" + t, ...o}); }

  // ---------- loading and defaults ----------
  async load() {
    this.draw();
    try {
      const d = this.d = await this.ws("discover");
      const [mp, bs, sd] = await Promise.all([d.meter ? this.ws("meter_profile", {days: 21}).catch(() => null) : null,
        d.burner ? this.ws("burner_stats", {days: 14}).catch(() => null) : null, d.collector ? this.ws("solar_days", {days: 15}).catch(() => null) : null]);
      this.mp = mp; this.bs = bs; this.sd = sd;
      let saved = null; try { saved = JSON.parse(sessionStorage.getItem(KEY)); } catch (_) {}
      this.a = this.defaults(clone(saved?.a || d.answers || {}));
      this.k = saved ? saved.k || 0 : 0; this.visited = new Set(saved?.v || []);
      if (this.startStep != null) { this.k = this.startStep; for (let i = 0; i < this.k; i++) this.visited.add(i); }
      this.state = "ok"; this.tidy();
      if (this.k >= 5) { try { const s = await this.ws("diagnose_status"); if (s.done) this.res = s.result; } catch (_) {} }
      if (!this.active().includes(this.k)) this.k = this.active().find(i => i > this.k) ?? this.active().at(-1);
      this.enter(true);
    } catch (e) { this.state = "err"; this.error = e?.message || String(e); this.draw(); }
  }
  defaults(a) {
    const d = this.d, rooms = d.rooms || [];
    a.energies ??= Object.keys(d.energies || {}).filter(e => d.energies[e] != null);
    a.kinds ??= {}; a.temps ??= {};
    for (const r of rooms) {
      a.kinds[r.name] ??= r.kind || "living";
      a.temps[r.name] ??= r.temp || (r.probes?.find(p => p.recommended) || r.probes?.[0])?.entity || null;
    }
    const heated = rooms.filter(r => a.kinds[r.name] !== "off").map(r => r.name);
    a.serve ??= {rad: heated};
    if (!a.feed) {
      a.feed = {};
      for (const [id, , circ] of EMI) {
        const c = EMI_NRG[id].filter(e => a.energies.includes(e) && (!circ || e !== "elec" || a.energies.length === 1));
        a.feed[id] = Object.fromEntries(c.map(e => [e, "backup"]));
      }
    }
    if (d.buffer) a.buffer ??= {kw: d.buffer.kw, litres: d.buffer.litres};
    const sg = this.mp?.suggest;
    a.schedule ??= {enabled: true, weekday: sg?.weekday || ["05:30", "21:00"], weekend: sg?.weekend || ["06:00", "22:00"]};
    a.cold ??= 17;
    if (!("away" in a)) a.away = d.alarms?.[0]?.entity || null;
    const ents = [...(d.climates || []), ...(d.selects || [])];
    a.presets ??= {};
    for (const s of SIT) {
      a.presets[s] ??= {};
      for (const e of ents) a.presets[s][e.entity] ??= d.preset_guess?.[s]?.[e.entity] ?? (e.presets || e.options || [])[0];
    }
    a.piloted ??= ents.map(e => e.entity);
    a.solar_first ??= true;
    a.burner_guard ??= {enabled: true, min_on: 20, min_off: 20};
    if (!a.price?.unit) { const u = a.energies.includes("oil") ? "eur_l_oil" : a.energies.includes("wood") && !a.energies.includes("gas") ? "eur_kg_pellets" : "eur_kwh"; a.price = {value: PRICE[u], unit: u}; }
    return a;
  }
  save() { try { sessionStorage.setItem(KEY, JSON.stringify({a: this.a, k: this.k, v: [...(this.visited || [])]})); } catch (_) {} }

  // ---------- derived ----------
  heated() { return (this.d.rooms || []).map(r => r.name).filter(n => this.a.kinds[n] !== "off"); }
  used() { return EMI.filter(([id]) => (this.a.serve[id] || []).some(n => this.heated().includes(n))); }
  canRun(id) { return EMI_NRG[id].filter(e => this.a.energies.includes(e)); }
  tidy() {  // energies left out of the mix go, single-choice modes are filled, exactly one main
    const a = this.a; a.feed ??= {};
    for (const [id] of EMI) {
      const f = a.feed[id] ??= {};
      Object.keys(f).forEach(e => { if (!a.energies.includes(e)) delete f[e]; });
      const c = this.canRun(id); if (c.length === 1 && !f[c[0]]) f[c[0]] = "main";
    }
    for (const [id] of this.used()) {  // each mode has its own main: the only energy, else the first that is not the sun
      const f = a.feed[id], ks = Object.keys(f);
      if (ks.length && !ks.some(e => f[e] === "main")) f[ks.find(e => e !== "solar") || ks[0]] = "main";
    }
  }
  skip(i) {
    const id = STEPS[i], a = this.a, d = this.d;
    if (id === "feed") { this.tidy(); return this.used().every(([x]) => this.canRun(x).length <= 1); }
    if (id === "buffer") return !d.buffer;
    if (id === "solar") return !d.collector || !a.energies.includes("solar");
    return false;
  }
  active() { return STEPS.map((_, i) => i).filter(i => !this.skip(i)); }
  entities() { return [...(this.d.climates || []), ...(this.d.selects || [])]; }
  burnerCard() { return !!this.d.burner && (this.a.energies.includes("oil") || this.a.energies.includes("gas")); }
  build() {  // the answers object, exactly as in the contract
    const a = this.a, H = this.heated(), o = {energies: a.energies, kinds: a.kinds, temps: {}, serve: {}, feed: {}};
    H.forEach(n => { if (a.temps[n]) o.temps[n] = a.temps[n]; });
    for (const [id] of this.used()) { o.serve[id] = (a.serve[id] || []).filter(n => H.includes(n)); o.feed[id] = a.feed[id]; }
    if (this.d.buffer && a.buffer) o.buffer = a.buffer;
    Object.assign(o, {schedule: a.schedule, cold: Number(a.cold), away: a.away || null, presets: a.presets, piloted: a.piloted,
      solar_first: !!a.solar_first, burner_guard: a.burner_guard, price: {value: Number(a.price.value) || 0, unit: a.price.unit}});
    return o;
  }

  // ---------- navigation ----------
  go(dir) {
    const act = this.active(); let p = act.indexOf(this.k) + dir;
    if (dir < 0 && STEPS[act[p]] === "analysis") p--;  // Back from the results skips the analysis, else it replays and loops
    if (act[p] != null) { this.k = act[p]; this.picked = null; this.enter(); }
  }
  jump(i) { this.k = i; this.picked = null; this.enter(); }
  enter(first) {
    this.stopAn();
    if (first && STEPS[this.k] === "analysis") this.k = this.active().find(i => i > this.k);  // a reload never lands in the middle of a run
    const id = STEPS[this.k]; this.visited.add(this.k); this.save();
    if (id === "analysis") this.startAn();
    if (id === "done") this.ws("replay").then(r => { this.rp = r; this.drawPrev(); }).catch(() => { this.rp = null; });
    this.draw(); if (!first) this.scrollIntoView?.({block: "start"});
  }
  startAn() {
    this.an = {p: 0, real: 0, t0: Date.now(), done: false, error: null};
    this.ws("diagnose", {answers: this.build()}).catch(e => { this.an.error = e?.message || String(e); this.draw(); });
    this._poll = setInterval(async () => {
      try { const s = await this.ws("diagnose_status"); if (s.error) { this.an.error = s.error; this.stopAn(); return this.draw(); }
        this.an.real = Number(s.progress) || 0; if (s.done) { this.an.done = true; this.res = s.result; } } catch (_) {}
    }, 1000);
    this._tick = setInterval(() => this.tick(), 100);
  }
  stopAn() { clearInterval(this._poll); clearInterval(this._tick); this._poll = this._tick = null; }
  tick() {  // real progress, plus a smooth creep that never passes 90 % before the end
    const an = this.an; if (!an || an.error) return;
    const creep = .9 * (1 - Math.exp(-(Date.now() - an.t0) / 25000));
    an.p = Math.max(an.p, an.done ? 1 : Math.min(.9, Math.max(an.real, creep)));
    const ring = this.$("ring"); if (!ring) return;
    ring.setAttribute("stroke-dasharray", `${2 * Math.PI * 36 * an.p} 999`);
    const rooms = this.heated(), n = Math.min(rooms.length, Math.floor(an.p * rooms.length));
    this.$("now").textContent = this.tr("working", {w: an.p < .1 ? this.tr("wHist") : an.p >= 1 ? "✅" : "🏠 " + rooms[Math.min(n, rooms.length - 1)]});
    this.sr.querySelectorAll("#anl li").forEach((li, i) => { li.className = i < n ? "ok" : ""; li.firstChild.textContent = i < n ? "✓ " : "· "; });
    if (an.p >= 1 && !an.moved) { an.moved = true; this.stopAn(); setTimeout(() => { if (STEPS[this.k] === "analysis") this.go(1); }, 500); }
  }
  async finish() {
    this.ui.saving = true; this.ui.err = null; this.draw();
    try {
      await this.ws("save", {answers: this.build()});
      try { sessionStorage.removeItem(KEY); } catch (_) {}
      this.dispatchEvent(new CustomEvent("house-inertia-wizard-done", {bubbles: true, composed: true}));
    } catch (e) { this.ui.err = e?.message || String(e); }
    this.ui.saving = false; this.draw();
  }

  // ---------- events ----------
  drop(id, from, to) {
    const a = this.a, id0 = STEPS[this.k];
    if (id0 === "kinds") a.kinds[id] = to;
    else if (id0 === "serve") { const s = a.serve[id] ??= []; if (from && from !== to && s.includes(from)) s.splice(s.indexOf(from), 1); if (!s.includes(to)) s.push(to); }
    this.picked = null; this.tidy(); this.save(); this.draw();
  }
  onClick(e) {
    const t = e.target, a = this.a, g = s => t.closest(s);
    if (g("#bk")) return this.go(-1);
    if (g("#nx")) return STEPS[this.k] === "done" ? this.finish() : this.go(1);
    if (g("#rt")) { this.ui.err = null; this.an = null; return this.enter(); }
    let b;
    if ((b = g("[data-nrg]"))) { const i = a.energies.indexOf(b.dataset.nrg); i < 0 ? a.energies.push(b.dataset.nrg) : a.energies.splice(i, 1); this.tidy(); }
    else if ((b = g("[data-rm]"))) { const s = a.serve[b.dataset.rm]; s.splice(s.indexOf(b.dataset.room), 1); this.tidy(); }
    else if ((b = g("[data-fe]"))) { const f = a.feed[b.dataset.fe], x = b.dataset.e; f[x] ? delete f[x] : (f[x] = "backup"); this.tidy(); }
    else if ((b = g("[data-fr]"))) { if (b.dataset.v === "main") { const f = a.feed[b.dataset.fr]; Object.keys(f).forEach(k => (f[k] = "backup")); /* one main per mode */ } a.feed[b.dataset.fr][b.dataset.e] = b.dataset.v; }
    else if ((b = g("[data-dd]"))) { const same = this.picked && this.picked.id === b.dataset.id && this.picked.from === (b.dataset.from || ""); this.picked = same ? null : {id: b.dataset.id, from: b.dataset.from || ""}; }
    else if ((b = g("[data-to]")) && this.picked) return this.drop(this.picked.id, this.picked.from, b.dataset.to);
    else return;
    this.save(); this.draw();
  }
  onInput(e, commit) {  // text fields only refresh the preview (keeps the focus); the rest redraws
    const t = e.target, a = this.a, ds = t.dataset;
    const num = () => parseFloat(String(t.value).replace(",", "."));
    if (ds.probe) a.temps[ds.probe] = t.value;
    else if (t.id === "mk") a.schedule.enabled = t.checked;
    else if (ds.sch) { const [w, i] = ds.sch.split(":"); a.schedule[w][+i] = t.value || a.schedule[w][+i]; }
    else if (t.id === "cold") a.cold = num();
    else if (t.id === "away") a.away = t.value || null;
    else if (ds.ps) { const [s, grp] = ds.ps.split("|"); this.groups().find(x => x.key === grp).ents.forEach(en => (a.presets[s][en.entity] = t.value)); }
    else if (ds.pi) { const i = a.piloted.indexOf(ds.pi); t.checked ? i < 0 && a.piloted.push(ds.pi) : i >= 0 && a.piloted.splice(i, 1); }
    else if (t.id === "sf") a.solar_first = t.checked;
    else if (t.id === "bg") a.burner_guard.enabled = t.checked;
    else if (ds.bg) a.burner_guard[ds.bg] = num() || 0;
    else if (t.id === "pv") a.price.value = num();
    else if (t.id === "pu") a.price.unit = t.value;
    else if (ds.buf) {
      const u = this.ui, p = ds.buf === "p";
      if (t.tagName === "SELECT") {  // unit change: the shown number converts, the stored value does not move
        const f = +t.value, inp = this.$(p ? "bufp" : "bufv"), old = u[p ? "pf" : "vf"] ?? 1;
        inp.value = String(+(parseFloat(inp.value.replace(",", ".")) * old / f).toPrecision(4)); u[p ? "pf" : "vf"] = f;
      }
      const pv = parseFloat(String(this.$("bufp").value).replace(",", ".")) * (u.pf ?? 1), vv = parseFloat(String(this.$("bufv").value).replace(",", ".")) * (u.vf ?? 1);
      if (pv > 0 && vv > 0) a.buffer = {kw: +pv.toPrecision(5), litres: +vv.toPrecision(5)};
    } else return;
    this.save();
    if (!commit && t.type !== "checkbox" && t.tagName !== "SELECT") return this.drawPrev();
    ["mk", "sf", "bg"].includes(t.id) ? this.draw() : this.drawPrev();
  }

  // ---------- drawing ----------
  draw() {
    this.drawRail(); this.drawMain(); this.drawPrev();
    this.$("w").classList.toggle("an", this.state === "ok" && STEPS[this.k] === "analysis");
  }
  drawRail() {
    if (this.state !== "ok") { this.$("rail").innerHTML = ""; return; }
    const names = this.tr("names");
    this.$("rail").innerHTML = `<h3>${esc(this.tr("title"))}</h3><ol>` + STEPS.map((_, i) => {
      const sk = this.skip(i), cls = sk ? "skip" : i === this.k ? "cur" : i < this.k && this.visited.has(i) ? (STEPS[i] === "analysis" ? "done ro" : "done") : "";
      return `<li class="${cls}" data-i="${i}"${cls === "done" ? " tabindex=0" : ""}><i>${cls.startsWith("done") ? "✓" : sk ? "–" : this.active().indexOf(i) + 1}</i><span>${esc(names[i])}</span></li>`; }).join("") + "</ol>";
  }
  drawMain() {
    const m = this.$("main");
    if (this.state === "loading") { m.innerHTML = `<div class="msg">${this.tr("loading")}</div>`; return; }
    if (this.state === "err") { m.innerHTML = `<div class="msg">${esc(this.tr("err", {e: this.error}))}</div>`; return; }
    const id = STEPS[this.k], act = this.active(), pos = act.indexOf(this.k), n = this.k, tr = k => this.tr(k);
    const q = id === "analysis" ? tr("q5") : tr("q" + n), help = tr("h" + n);
    const body = this["b_" + id]();
    const nextTxt = pos === act.length - 1 ? (this.ui.saving ? tr("saving") : tr("finish")) : STEPS[act[pos + 1]] === "analysis" ? tr("analyse") : tr("next");
    m.innerHTML = `<div class="stepno">${this.tr("stepOf", {n: pos + 1, m: act.length})}</div><h1>${esc(q)}</h1>${typeof help === "string" && id !== "analysis" ? `<p class="lead">${help}</p>` : ""}${body}`
      + (id === "analysis" ? "" : `<div class="foot"><button class="sec" id="bk" style="visibility:${pos ? "visible" : "hidden"}">${tr("back")}</button><button class="prim ${nextTxt === tr("analyse") ? "go" : ""}" id="nx" ${this.ui.saving ? "disabled" : ""}>${nextTxt}</button></div>`)
      + (this.ui.err && id === "done" ? `<p class="help" style="color:var(--warm)">${esc(this.tr("err", {e: this.ui.err}))}</p>` : "");
    if (id === "analysis") this.tick();
  }
  nm(kind, k) { return this.tr(kind)[k]; }
  field(id, label, val, unit, help, units, dk) {
    return `<div class="f"><label for="${id}">${label}</label>` + (units
      ? `<div class="u"><input id="${id}" type="text" inputmode="decimal" value="${val}" data-buf="${dk}"><select data-buf="${dk}" aria-label="${esc(label)}">${units.map(([nm, f]) => `<option value="${f}" ${(this.ui[dk === "p" ? "pf" : "vf"] ?? 1) === f ? "selected" : ""}>${nm}</option>`).join("")}</select></div>`
      : `<div class="u"><input id="${id}" type="text" inputmode="decimal" value="${val}"> <span>${unit}</span></div>`) + `</div><p class="help">${help}</p>`;
  }
  chip(id, room) {
    const [, ic] = EMI.find(x => x[0] === id), pk = this.picked && this.picked.id === id && this.picked.from === (room || "");
    return `<span class="ch ${pk ? "pk" : ""}" draggable="true" data-dd="1" data-id="${id}" ${room ? `data-from="${esc(room)}"` : ""}>${ic} ${esc(this.nm("emi", id))}${room ? ` <b data-rm="${id}" data-room="${esc(room)}" title="×">×</b>` : ""}</span>`;
  }
  roomTemp(r) { const p = r.probes?.find(p => p.entity === this.a.temps[r.name]) || r.probes?.[0]; return p?.value ?? r.temp_value; }
  b_energies() {
    return `<div class="big">${NRG.map(([id, ic]) => { const f = this.d.energies?.[id];
      return `<button class="nrg ${this.a.energies.includes(id) ? "on" : ""}" data-nrg="${id}" aria-pressed="${this.a.energies.includes(id)}"><span>${ic}</span>${this.nm("nrg", id)}${f ? `<small>${esc(this.tr("found", {l: f}))}</small>` : ""}</button>`; }).join("")}</div>`;
  }
  b_kinds() {
    return `<div class="lanes">${KINDS.map(([k, ic]) => `<div class="lane ${k === "off" ? "off" : ""}" data-to="${k}"><h5>${ic} ${this.nm("kinds", k)}<small>${this.nm("kindsHelp", k)}</small></h5><div class="cards">`
      + ((this.d.rooms || []).filter(r => this.a.kinds[r.name] === k).map(r => { const v = this.roomTemp(r);
        return `<span class="card ${this.picked?.id === r.name ? "pk" : ""}" draggable="true" data-dd="1" data-id="${esc(r.name)}">${esc(r.name)}${v != null ? ` <small>${this.nf(v)} °C</small>` : ""}</span>`; }).join("") || `<span class="ph">${this.tr("dragRoom")}</span>`) + "</div></div>").join("")}</div>`;
  }
  b_serve() {
    return `<div class="pal">${EMI.map(([id]) => this.chip(id)).join("")}</div>` + this.heated().map(n => `<div class="drop" data-to="${esc(n)}"><div class="dn">${esc(n)}<small>${this.nm("kinds", this.a.kinds[n])}</small></div><div class="dc">`
      + (EMI.filter(([id]) => (this.a.serve[id] || []).includes(n)).map(([id]) => this.chip(id, n)).join("") || `<span class="ph">${this.tr("dropHere")}</span>`) + "</div></div>").join("");
  }
  b_feed() {
    this.tidy();
    return this.used().map(([id, ic]) => { const f = this.a.feed[id];
      return `<div class="fd"><h4>${ic} ${this.nm("emi", id)}</h4><div class="fr"><small>${this.tr("fedBy")}</small>${this.canRun(id).map(e => `<button class="rc ${f[e] ? "on" : ""}" data-fe="${id}" data-e="${e}">${NRG.find(x => x[0] === e)[1]} ${this.nm("nrg", e)}</button>`).join("")}</div>`
        + (Object.keys(f).length < 2 ? [] : Object.keys(f)).map(e => `<div class="fr"><span class="fe">${NRG.find(x => x[0] === e)[1]} ${this.nm("nrg", e)}</span><span class="seg">${["main", "backup"].map(r =>
          `<button data-fr="${id}" data-e="${e}" data-v="${r}" data-tip="${esc(this.tr(r === "main" ? "tipMain" : "tipBackup"))}" class="${f[e] === r ? "on" : ""}">${this.tr(r)}</button>`).join("")}</span></div>`).join("") + "</div>"; }).join("");
  }
  b_buffer() {
    const b = this.a.buffer || {}, u = this.ui, p = b.kw / (u.pf ?? 1), v = b.litres / (u.vf ?? 1);
    return this.field("bufp", this.tr("burnerPower"), +Number(p).toPrecision(4), "", this.tr("burnerHelp"), PKW, "p") + this.field("bufv", this.tr("tankVol"), +Number(v).toPrecision(4), "", this.tr("tankHelp"), VL, "v");
  }
  b_analysis() {
    const an = this.an || {}, rooms = this.heated();
    if (an.error) return `<p>${esc(this.tr("anErr", {e: an.error}))}</p><button class="prim" id="rt">${this.tr("retry")}</button> <button class="sec" id="bk">${this.tr("back")}</button>`;
    return `<p>${this.tr("a5")}</p><div class="an-box"><svg width="84" height="84" viewBox="0 0 84 84"><circle cx="42" cy="42" r="36" fill="none" style="stroke:var(--rule)" stroke-width="6"/><circle cx="42" cy="42" r="36" fill="none" style="stroke:var(--pri)" stroke-width="6" id="ring" stroke-dasharray="0 999" transform="rotate(-90 42 42)" stroke-linecap="round"/></svg>
      <p style="margin-top:8px" id="now"></p><p class="help" style="margin:0">${this.tr("wMin")}</p><ul id="anl">${rooms.map(n => `<li><span>· </span>${esc(n)}</li>`).join("")}</ul></div>`;
  }
  resText(r, probe) {  // one line and one tooltip per room, from the diagnosis result (the backend gives no reason: derived here)
    const t = (k, o) => this.tr(k, o || {}), q = r.quality || "C", n = r.hours ?? 0, m = r.needed ?? 336, bits = [];
    const isRad = /radiat|radiateur|trv|tête|tete|head/i.test(`${probe?.label || ""} ${probe?.entity || ""}`);
    if (r.none) return {d: t("resNone"), b: t("qC"), c: "C", w: t("resNoneTip")};
    if (r.tau != null) bits.push(t("resTau", {t: this.nf(r.tau, 0)}));
    const st = Array.isArray(r.effects) ? (r.effects.find(e => e.kind === "stove")?.k ?? null) : (typeof r.effects?.stove === "number" ? r.effects.stove : null);  // backend: model effects [{name, label, kind, k}]
    if (st != null) bits.push(t("stoveEff", {v: this.nf(st)}));
    else if (r.err24 != null) bits.push(t("resErr", {e: this.nf(r.err24)}));
    if (q === "C") return isRad ? {d: t("resRad"), b: t("qC"), c: "C", w: t("resRadTip")}
      : n < m ? {d: [bits[0], t("resLittle")].filter(Boolean).join(" · "), b: t("qC"), c: "C", w: t("resLittleTip", {n, m})} : {d: bits.join(" · "), b: t("qC"), c: "C", w: t("resNoneTip")};
    if (r.state === "learning" || n < m) return {d: bits.join(" · "), b: t("qLearn"), c: q, w: t("resSoon", {n, m, e: this.nf(r.err24 ?? 0), d: Math.max(1, Math.round((m - n) / 24))})};
    return {d: bits.join(" · "), b: t("q" + q), c: q, w: q === "A" ? t("resOk", {n, e: this.nf(r.err24 ?? 0)}) : t("resFair", {n, m})};
  }
  b_results() {
    const rs = this.res?.rooms || [];
    return this.heated().map(n => {
      const r = rs.find(x => x.name === n) || {none: true}, room = this.d.rooms.find(q => q.name === n), p = room?.probes || [], x = this.resText(r, p.find(q => q.entity === this.a.temps[n]) || p[0]);
      return `<div class="res"><div class="top"><span>${esc(n)}<small>${esc(x.d)}</small></span><span class="badge b-${x.c}" data-tip="${esc(x.w)}" tabindex="0">${esc(x.b)} ⓘ</span></div>`
        + (p.length > 1 ? `<select data-probe="${esc(n)}" title="${esc(this.tr("thermo"))}">${p.map(q => `<option value="${esc(q.entity)}" ${q.entity === this.a.temps[n] ? "selected" : ""}>🌡 ${esc(q.label)} · ${this.nf(q.value)} °C${q.recommended ? " (" + this.tr("recommended") + ")" : ""}</option>`).join("")}</select>` : "") + "</div>"; }).join("")
      + (this.used().some(([id]) => id === "fire") && this.res?.stove_hours > 0 ? `<p class="info">${this.tr("stoveSeen", {h: Math.round(this.res.stove_hours)})}</p>` : "");
  }
  b_schedule() {
    const s = this.a.schedule, al = this.d.alarms || [], t = k => this.tr(k);
    const row = (w, l) => `<div class="wk"><span>${l}</span><input type="time" data-sch="${w}:0" value="${s[w][0]}"> <i>→</i> <input type="time" data-sch="${w}:1" value="${s[w][1]}"></div>`;
    return `<div class="card2"><label class="chk"><input type="checkbox" id="mk" ${s.enabled ? "checked" : ""}> <b>${t("mk")}</b></label>`
      + (s.enabled ? `<p class="help" style="margin:2px 0 8px">${t("mkHelp")}</p>${this.mp ? `<p style="margin:0 0 6px">${this.tr("meterTxt", {e: esc(this.mp.entity || "")})}</p>` : ""}${row("weekday", t("weekdays"))}${row("weekend", t("weekend"))}<p class="help" style="margin:8px 0 0" id="ton">${this.tonight()}</p>` : "") + "</div>"
      + this.field("cold", t("cold"), this.nf(this.a.cold), "°C", t("coldHelp"))
      + `<div class="f"><label for="away">${t("empty")}</label><div class="u"><select id="away" style="flex:1;font-size:15px">${al.map(x => `<option value="${esc(x.entity)}" ${x.entity === this.a.away ? "selected" : ""}>🔒 ${esc(x.name)}</option>`).join("")}<option value="" ${this.a.away ? "" : "selected"}>${t("noAlarm")}</option></select></div></div><p class="help">${t("alarmHelp")}</p>`;
  }
  tonight() { const w = toH(this.a.schedule.weekday[0]); return this.tr("tonight", {t: hm(w - .5), w: hm(w)}); }
  groups() {  // entities with the same preset list share a column
    const g = {};
    for (const e of this.entities()) { const o = e.presets || e.options || [], k = o.join("|"); (g[k] ??= {key: k, opts: o, ents: []}).ents.push(e); }
    return Object.values(g);
  }
  b_presets() {
    const t = k => this.tr(k), G = this.groups(), a = this.a;
    const head = g => g.ents.length > 1 ? esc(t("radN").replace("{n}", g.ents.length)) : esc(g.ents[0].name);
    return `<div class="card2"><b>🎛 ${t("pilotTitle")}</b><p class="help" style="margin:2px 0 8px">${t("pilotHelp")}</p><div class="tw"><table class="pm"><tr><th>${t("situation")}</th>${G.map(g => `<th title="${esc(g.ents.map(e => e.name).join(", "))}">${head(g)}</th>`).join("")}</tr>`
      + SIT.map(s => `<tr><td>${SITI[s]} ${t("sit")[s]}<small>${t("sitHelp")[s]}</small></td>${G.map(g => { const cur = a.presets[s][g.ents[0].entity];
        return `<td><select data-ps="${s}|${esc(g.key)}">${g.opts.map(o => `<option ${o === cur ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></td>`; }).join("")}</tr>`).join("") + `</table></div>`
      + `<div class="grp">${t("drive")}</div>` + this.entities().map(e => `<div class="prow"><label><input type="checkbox" data-pi="${esc(e.entity)}" ${a.piloted.includes(e.entity) ? "checked" : ""}> ${esc(e.name)}<small>${esc(e.area || (e.central ? "" : ""))}</small></label></div>`).join("")
      + `<p class="help" style="margin:8px 0 0">${t("pilotNote")}</p><p class="help" style="margin:6px 0 0">${t("guards")}</p></div>`;
  }
  solarStats() {
    const days = this.sd?.days || []; if (!days.length) return null;
    const thr = this.sd.threshold ?? 50, top = days.reduce((m, d) => (d.max > m.max ? d : m), days[0]);
    return {n: this.sd.sunny ?? days.filter(d => d.max > thr).length, m: days.length, t: thr, x: Math.round(top.max), d: this.dayLbl(top.date)};
  }
  dayLbl(s) { const d = new Date(String(s).slice(0, 10) + "T12:00"); return isNaN(d) ? String(s) : d.toLocaleDateString(this.L, {day: "numeric", month: "short"}); }
  b_solar() {
    const st = this.solarStats(), t = k => this.tr(k);
    return `<div class="card2"><b>☀ ${t("sunTitle")}</b><p class="help" style="margin:2px 0 6px">${t("sunHelp")}</p>${st ? `<p style="margin:0 0 6px">${this.tr("sunStat", st)}</p>` : ""}`
      + `<label class="chk" style="font-size:14px"><input type="checkbox" id="sf" ${this.a.solar_first ? "checked" : ""}> <b>${t("sunChk")}</b></label>` + (this.a.solar_first ? `<p class="help" style="margin:6px 0 0">${t("sunWhy")}</p>` : "") + "</div>";
  }
  b_burner() {
    const t = k => this.tr(k), g = this.a.burner_guard, bs = this.bs, p = this.a.price;
    let h = "";
    if (this.burnerCard()) {
      h += `<div class="card2"><b>🔥 ${t("burnTitle")}</b>`;
      if (bs) h += `<p class="help" style="margin:2px 0 6px">${this.tr("burnHelp", {d: 14})}</p><p style="margin:0 0 6px">${this.tr("burnStat", {s: bs.starts, m: Math.round(bs.median_min), x: bs.short, t: bs.short_threshold ?? 15})}</p>`;
      h += `<label class="chk" style="font-size:14px"><input type="checkbox" id="bg" ${g.enabled ? "checked" : ""}> <b>${t("burnChk")}</b></label>`;
      if (g.enabled) h += `<div class="wk"><span style="width:150px">${t("minOn")}</span><input type="number" data-bg="min_on" min="0" value="${g.min_on}"> ${t("min")}</div><div class="wk"><span style="width:150px">${t("minOff")}</span><input type="number" data-bg="min_off" min="0" value="${g.min_off}"> ${t("min")}</div><p class="help" style="margin:6px 0 0">${t("burnNote")}</p>`;
      h += "</div>";
    }
    return h + `<div class="f"><label for="pv">${t("price")}</label><div class="u"><input id="pv" type="text" inputmode="decimal" value="${this.nf(p.value, 2)}"><select id="pu">${Object.keys(PRICE).map(u => `<option value="${u}" ${u === p.unit ? "selected" : ""}>${this.tr("pu")[u]}</option>`).join("")}</select></div></div><p class="help">${t("priceHelp")}</p>`;
  }
  b_done() {
    const t = k => this.tr(k), a = this.a, l = [a.schedule.enabled ? t("cSched") : null, this.tr("cCtl", {n: a.piloted.length}), t("cSw"), t("cCold"), t("cPanel")].filter(Boolean).join(" · ");
    return `<div class="card2" style="background:none;border-color:var(--rule)"><b>📊 ${t("saved")}</b><div class="big2" style="font-size:30px;color:var(--ink)">0 <small>${t("savedUnit")}</small></div><p class="help" style="margin:2px 0 0">${t("savedHelp")}</p></div><p class="info">${this.tr("created", {l})}</p>`;
  }

  // ---------- preview column ----------
  drawPrev() {
    if (this.state !== "ok") { this.$("prev").innerHTML = ""; return; }
    const id = STEPS[this.k], P = this["p_" + id]; this.$("prev").innerHTML = P ? P.call(this) : "";
    const ton = this.$("ton"); if (ton && id === "schedule") ton.textContent = this.tonight();
  }
  why(title, svg, txt) { return `<div class="why"><b>💡 ${title}</b>${svg}<span>${txt}</span></div>`; }
  summary() {
    const a = this.a, rows = this.heated().map(n => { const em = EMI.filter(([id]) => (a.serve[id] || []).includes(n)).map(([id, ic]) => ic).join(" ");
      return `<div class="rr"><span>${esc(n)}</span><span>${em || `<small>${this.tr("noRoom")}</small>`}</span></div>`; }).join("");
    const en = a.energies.map(e => `${NRG.find(x => x[0] === e)[1]} ${this.nm("nrg", e)}`).join(" · ");
    return `<div class="pc sum"><b>${this.tr("sumRooms")}</b>${rows}<p class="help" style="margin:8px 0 0">${this.tr("energies")} : ${en}</p></div>`;
  }
  p_energies() { return this.why(this.tr("why"), this.svgInertia(), this.tr("whyInertia")); }
  p_kinds() { return this.summary(); }
  p_serve() { return this.summary(); }
  p_feed() { return this.summary(); }
  p_buffer() { const b = this.a.buffer || {}; return this.why(this.tr("why"), this.svgBuffer(b.kw, b.litres), this.tr("whyBuf")); }
  p_results() {
    return this.why(this.tr("why"), this.svgInertia(), this.tr("whyInertia"))
      + (this.heated().some(n => (this.d.rooms.find(r => r.name === n)?.probes || []).length > 1) ? this.why(this.tr("thermo"), this.svgProbe(), this.tr("probeNote")) : "")
      + (this.used().some(([id]) => id === "fire") && this.res?.stove_hours > 0 ? this.why("🔥", this.svgStove(), this.tr("stoveSeen", {h: Math.round(this.res.stove_hours)})) : "");
  }
  p_schedule() {
    const s = this.a.schedule;
    return this.why(this.tr("why"), this.svgNight(toH(s.weekday[0]), toH(s.weekday[1]), this.a.cold), this.tr("whyNight")) + (this.mp ? `<div class="pc"><b>📈 ${this.tr("histT", {e: esc(this.mp.entity || "")})}</b>${this.svgHist()}</div>` : "");
  }
  p_presets() {
    const a = this.a, ents = this.entities().filter(e => a.piloted.includes(e.entity));
    return `<div class="pc sum"><b>🎛 ${this.tr("drive")}</b>` + SIT.map(s => `<div class="rr"><span>${SITI[s]} ${this.tr("sit")[s]}</span><small>${esc([...new Set(ents.map(e => a.presets[s][e.entity]))].join(" · "))}</small></div>`).join("") + "</div>";
  }
  p_solar() { return this.sd?.days?.length ? `<div class="pc"><b>☀ ${this.tr("sunTitle")}</b>${this.svgSolar()}<p class="help" style="margin:0">${this.tr("sunChart", {t: this.sd.threshold ?? 50})}</p></div>` : ""; }
  p_burner() {
    return this.burnerCard() && this.bs?.runs_by_day ? `<div class="pc"><b>🔥 ${this.tr("burnTitle")}</b>${this.svgRuns()}<p class="help" style="margin:0">${this.tr("burnChart", {t: this.bs.short_threshold ?? 15})}</p></div>` : "";
  }
  p_done() {
    const r = this.rp; if (!r) return "";
    const w = 220, aw = Math.round(w * r.after_kwh / r.before_kwh);
    return `<div class="pc"><b>🔍 ${this.tr("replay")}</b><div class="bars"><span>${this.tr("before")}</span><i style="width:${w}px;background:#adb5bd"></i><em>≈ ${Math.round(r.before_kwh)} kWh</em></div>`
      + `<div class="bars"><span>${this.tr("after")}</span><i style="width:${aw}px;background:#74b816"></i><em>≈ ${Math.round(r.after_kwh)} kWh</em></div>`
      + `<p style="margin:8px 0 0">${this.tr("replayTxt", {a: r.range_pct[0], b: r.range_pct[1]})}</p>${r.wake_held === false ? `<p class="help" style="color:var(--warm)">${this.tr("wakeLost")}</p>` : ""}<p class="help" style="margin:4px 0 0">${this.tr("replayNote")}</p></div>`;
  }

  // ---------- diagrams ----------
  svgInertia() {
    const t = k => ({en: {a: "What the room receives", b: "🔥 radiator or stove on", c: "What it feels (°C)", d: "the lag = inertia (τ)", e: "it keeps giving back", f: "heat after it stops"}, fr: {a: "Ce que la pièce reçoit", b: "🔥 radiateur ou poêle allumé", c: "Ce qu'elle ressent (°C)", d: "le retard = l'inertie (τ)", e: "elle continue de rendre", f: "la chaleur après l'arrêt"}}[this.L][k]);
    return `<svg viewBox="0 0 560 190" role="img">${sx(8, 16, t("a"), "ink", 'font-weight="700"')}<path d="M40 60 H170 V30 H330 V60 H520" fill="none" style="stroke:var(--warm)" stroke-width="3"/>${sx(200, 24, t("b"))}${sx(8, 96, t("c"), "ink", 'font-weight="700"')}
      <path d="M40 150 H170 C230 150 250 116 330 114 C380 113 420 145 520 150" fill="none" style="stroke:var(--ink)" stroke-width="3"/><path d="M170 150 H330 V108" fill="none" style="stroke:var(--mute)" stroke-dasharray="3 4"/>
      <path d="M175 162 H325" style="stroke:var(--cool)" stroke-width="2"/>${sx(250, 182, t("d"), "cool", 'text-anchor="middle"')}${sx(380, 92, t("e"), "warm")}${sx(380, 106, t("f"), "warm")}</svg>`;
  }
  svgProbe() {
    const fr = this.L === "fr", w = fr ? ["❌ tête de radiateur : 30 °C quand il chauffe,", "froide le reste du temps", "✅ thermomètre à 1,5 m, loin du", "radiateur, de la fenêtre et du soleil", "fenêtre"] : ["❌ radiator head: 30 °C when it heats,", "cold the rest of the time", "✅ thermometer at 1.5 m, away from the", "radiator, window and sun", "window"];
    return `<svg viewBox="0 0 560 170" role="img"><rect x="20" y="20" width="520" height="130" fill="none" style="stroke:var(--mute)" stroke-width="2" rx="4"/><rect x="34" y="96" width="70" height="44" fill="#fbe3d6" style="stroke:var(--warm)" rx="3"/><circle cx="108" cy="104" r="7" style="fill:var(--warm)"/>${sx(120, 92, w[0], "warm")}${sx(140, 108, w[1], "warm")}
      <circle cx="250" cy="70" r="8" style="fill:var(--ok)"/>${sx(264, 52, w[2], "ok")}${sx(282, 68, w[3], "ok")}<path d="M250 150 V80" fill="none" style="stroke:var(--mute)" stroke-dasharray="3 3"/><rect x="476" y="84" width="10" height="60" fill="#dbeafe" style="stroke:var(--cool)"/>${sx(450, 76, w[4], "cool")}</svg>`;
  }
  svgStove() {
    const fr = this.L === "fr";
    return `<svg viewBox="0 0 560 150" role="img">${sx(8, 16, fr ? "Sonde de pièce du circuit (près du poêle), 3 soirs" : "Circuit room probe (near the stove), 3 evenings", "ink", 'font-weight="700"')}
      <path d="M20 120 C60 118 80 116 100 118 L110 70 C130 60 150 66 170 100 C190 118 210 120 230 119 L240 64 C260 56 285 66 300 98 C320 118 360 120 380 120 L392 74 C410 62 440 70 460 102 C480 118 520 120 540 120" fill="none" style="stroke:var(--ink)" stroke-width="2.5"/>
      ${[110, 240, 392].map(x => `<rect x="${x - 6}" y="28" width="56" height="102" style="fill:var(--warm)" opacity=".12"/><text x="${x + 22}" y="44" text-anchor="middle" font-size="16">🔥</text>`).join("")}${sx(20, 145, fr ? "+2 à +3 °C en moins d'une heure, circuit à l'arrêt → c'est le poêle" : "+2 to +3 °C in under an hour, with the circuit not heating → it is the stove", "mute")}</svg>`;
  }
  svgBuffer(kw = 25, l = 1000) {
    const t = k => this.tr(k), nf = v => this.L === "fr" ? String(v).replace(".", ",") : String(v);
    return `<svg viewBox="0 0 560 160" role="img"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7c3a4"/><stop offset="1" stop-color="#cfe0fb"/></linearGradient></defs>
      <rect x="20" y="50" width="90" height="70" rx="8" fill="#fbe3d6" style="stroke:var(--warm)"/>${sx(65, 80, t("boiler"), "ink", 'text-anchor="middle" font-weight="700"')}${sx(65, 98, nf(+Number(kw).toPrecision(3)) + " kW", "warm", 'text-anchor="middle" font-weight="700"')}
      <path d="M110 85 H190" style="stroke:var(--warm)" stroke-width="3"/><rect x="200" y="20" width="110" height="130" rx="20" fill="url(#g)" style="stroke:var(--ink)"/>
      <text x="255" y="80" font-size="12" text-anchor="middle" font-weight="700" fill="#16181d">${t("tank")}</text><text x="255" y="98" font-size="12" text-anchor="middle" font-weight="700" fill="#16181d">${nf(+Number(l).toPrecision(4))} L</text>
      <circle cx="314" cy="40" r="5" style="fill:var(--warm)"/>${sx(322, 44, "68 °C")}<circle cx="314" cy="130" r="5" style="fill:var(--cool)"/>${sx(322, 134, "41 °C")}<path d="M380 85 H440" style="stroke:var(--warm)" stroke-width="3"/>
      <rect x="450" y="60" width="90" height="50" rx="4" fill="#fbe3d6" style="stroke:var(--warm)"/><text x="495" y="90" font-size="12" text-anchor="middle" fill="#16181d">${t("radiators")}</text>${sx(380, 140, t("perDeg"), "mute")}</svg>`;
  }
  svgNight(wake, eve, cold) {
    const rise = wake - .5;
    return `<svg viewBox="0 0 560 170" role="img"><path d="M30 50 C120 60 200 92 300 104 L330 106 C360 100 400 62 440 52 L540 50" fill="none" style="stroke:var(--ink)" stroke-width="3"/><path d="M300 104 C330 110 380 120 540 128" fill="none" style="stroke:var(--cool)" stroke-width="2" stroke-dasharray="5 4"/>
      <line x1="30" x2="540" y1="124" y2="124" style="stroke:var(--cool)" stroke-dasharray="2 3"/>${sx(34, 118, this.tr("coldLbl", {c: this.nf(cold)}), "cool")}<line x1="330" x2="330" y1="30" y2="150" style="stroke:var(--warm)"/>${sx(318, 162, this.tr("riseLbl", {t: hm(rise)}), "warm", 'text-anchor="end" font-weight="700"')}
      <line x1="440" x2="440" y1="30" y2="150" style="stroke:var(--ink)"/>${sx(446, 162, this.tr("wakeLbl", {t: hm(wake)}), "ink", 'font-weight="700"')}${sx(30, 40, hm(eve) + " · 20.5 °C")}${sx(380, 142, this.tr("noCtl"), "cool")}</svg>`;
  }
  svgHist() {
    const mp = this.mp, s = this.a.schedule, mx = Math.max(1, ...mp.weekday, ...mp.weekend), k = 30 / mx;
    const row = (v, y0, c, lbl, rng) => `<rect x="${2 + toH(rng[0]) * 17}" y="${y0 - 30}" width="${Math.max(0, (toH(rng[1]) - toH(rng[0])) * 17)}" height="32" rx="4" style="fill:${c}" opacity=".14"/>`
      + v.map((n, h) => `<rect x="${2 + h * 17}" y="${y0 - Math.max(.8, n * k)}" width="13" height="${Math.max(.8, n * k)}" rx="2" style="fill:${c}"/>`).join("") + `<text x="2" y="${y0 + 16}" font-size="10" style="fill:var(--mute)">${lbl}</text>`;
    return `<svg viewBox="0 0 412 112" role="img">${row(mp.weekday, 30, "var(--pri)", this.tr("weekdays"), s.weekday)}${row(mp.weekend, 86, "var(--warm)", this.tr("weekend"), s.weekend)}`
      + [[0, 8], [6, 110], [12, 212], [18, 314], [23, 399]].map(([h, x]) => `<text x="${x}" y="111" font-size="9" text-anchor="middle" style="fill:var(--mute)">${h}</text>`).join("") + "</svg>";
  }
  svgSolar() {
    const days = this.sd.days, thr = this.sd.threshold ?? 50, mx = Math.max(thr, ...days.map(d => d.max)), k = 56 / mx, W = 412 / days.length;
    return `<svg viewBox="0 0 412 76" role="img"><line x1="0" x2="412" y1="${60 - thr * k}" y2="${60 - thr * k}" style="stroke:var(--sun)" stroke-dasharray="3 3" opacity=".6"/>`
      + days.map((d, i) => { const h = Math.max(2, d.max * k), x = i * W + 4, dl = /^\d{4}-\d\d-\d\d/.test(String(d.date)) ? +String(d.date).slice(8, 10) : d.date;
        return `<rect x="${x}" y="${60 - h}" width="${W - 7}" height="${h}" rx="3" style="fill:${d.max > thr ? "var(--sun)" : "#adb5bd"}"/><text x="${x + (W - 7) / 2}" y="72" font-size="9" text-anchor="middle" style="fill:var(--mute)">${dl}</text>`; }).join("") + "</svg>";
  }
  svgRuns() {
    const bs = this.bs, thr = bs.short_threshold ?? 15, days = Object.entries(bs.runs_by_day || {}).sort((a, b) => b[1].length - a[1].length).slice(0, 3).sort((a, b) => a[0] < b[0] ? -1 : 1);
    if (!days.length) return "";
    const sc = Math.min(1.6, Math.min(...days.map(([, r]) => (330 - 5 * r.length) / r.reduce((x, y) => x + y, 0))));
    return `<svg viewBox="0 0 412 ${days.length * 28 + 6}" role="img">` + days.map(([d, r], i) => { let x = 2;
      return `<text x="2" y="${i * 28 + 15}" font-size="11" style="fill:var(--mute)">${esc(new Date(d + "T12:00").toLocaleDateString(this.L, {weekday: "short", day: "numeric", month: "short"}))}</text><g transform="translate(78,${i * 28})">`
        + r.map(m => { const w = m * sc, s = `<rect x="${x}" y="4" width="${w}" height="14" rx="3" style="fill:${m <= thr ? "var(--warm)" : "#adb5bd"}"/>`; x += w + 5; return s; }).join("") + "</g>"; }).join("") + "</svg>";
  }
}
if (!customElements.get("house-inertia-wizard")) customElements.define("house-inertia-wizard", HouseInertiaWizard);
