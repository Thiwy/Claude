/**
 * Supprime de Google Agenda les séances du coach trail importées avant (toutes versions).
 *
 * Mode d'emploi :
 * 1. Va sur https://script.google.com → « Nouveau projet ».
 * 2. Colle tout ce fichier à la place du code existant, puis enregistre.
 * 3. Choisis la fonction « simuler » → Exécuter → autorise l'accès à ton agenda.
 *    Ouvre « Journal d'exécution » : vérifie la liste des séances trouvées (rien n'est supprimé).
 * 4. Si la liste est bonne, choisis la fonction « supprimer » → Exécuter.
 *
 * Ne touche qu'aux événements entre le 9 novembre 2026 et le 1er février 2027
 * dont le titre commence par 🚴 🏃 ⛰️ 💪 😴 ou 🏁 (les titres du plan).
 */
var DEBUT = new Date(2026, 10, 9);  // 9 novembre 2026 (mois commence à 0)
var FIN = new Date(2027, 1, 2);     // 2 février 2027
var MOTIF = /^(🚴|🏃|⛰️|⛰|💪|😴|🏁)/;

function trouver_() {
  var trouvees = [];
  CalendarApp.getAllOwnedCalendars().forEach(function (cal) {
    cal.getEvents(DEBUT, FIN).forEach(function (ev) {
      if (MOTIF.test(ev.getTitle())) trouvees.push({ cal: cal, ev: ev });
    });
  });
  return trouvees;
}

function simuler() {
  var t = trouver_();
  t.forEach(function (x) {
    Logger.log(x.cal.getName() + ' | ' + x.ev.getAllDayStartDate().toDateString() + ' | ' + x.ev.getTitle());
  });
  Logger.log(t.length + ' séances trouvées (rien supprimé).');
}

function supprimer() {
  var t = trouver_();
  t.forEach(function (x) { x.ev.deleteEvent(); Utilities.sleep(150); });
  Logger.log(t.length + ' séances supprimées.');
}
