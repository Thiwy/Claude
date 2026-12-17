"""Tests de la logique, sans MetaTrader 5 : py -I test_executeur.py"""
import json, os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import executeur_mt5 as ex

cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8"))
jour = datetime(2026, 11, 5)
p = lambda h, m: jour.replace(hour=h, minute=m)
# range 09:00-09:15 : haut 1.1010, bas 1.0990, milieu 1.1000
bougies = [(p(9, 0), 1.1010, 1.0995, 1.1000), (p(9, 5), 1.1005, 1.0990, 1.1002), (p(9, 10), 1.1008, 1.0996, 1.1004),
           (p(9, 15), 1.1009, 1.1000, 1.1006),   # reste dans le range
           (p(9, 20), 1.1022, 1.1005, 1.1020),   # clôture 1.1020 > 1.1010 : ACHAT à 09:25
           (p(9, 25), 1.1031, 1.1015, 1.1028),   # touche TP1 (1.1040) ? non
           (p(9, 30), 1.1045, 1.1025, 1.1042)]   # touche TP1 1.1040

# 1. range pas fini
assert ex.calculer_signal(bougies, 5, jour, p(9, 10), cfg)["statut"].startswith("range pas fini")
# 2. signal ACHAT, stop au milieu du range, TP1 = 1R, TP2 = 2R
r = ex.calculer_signal(bougies, 5, jour, p(9, 25), cfg)
s = r["signal"]
assert r["haut"] == 1.1010 and r["bas"] == 1.0990
assert s["sens"] == 1 and s["heure"] == p(9, 25) and s["entree"] == 1.1020
assert abs(s["stop"] - 1.1000) < 1e-9 and abs(s["tp1"] - 1.1040) < 1e-9 and abs(s["tp2"] - 1.1060) < 1e-9
# la bougie de 09:25 n'est pas clôturée à 09:28 : pas de suivi
assert not s["tp1_touche"]
# 3. suivi : TP1 touché à 09:30
s = ex.calculer_signal(bougies, 5, jour, p(9, 40), cfg)["signal"]
assert s["tp1_touche"] and s["resultat"] is None
# 4. stop et TP1 dans la même bougie : on compte le stop
pire = bougies[:5] + [(p(9, 25), 1.1045, 1.0995, 1.1010)]
s = ex.calculer_signal(pire, 5, jour, p(9, 40), cfg)["signal"]
assert s["resultat"] == "stop" and not s["tp1_touche"]
# 5. stop plafonné à 1 %
large = [(p(9, 0), 1.20, 1.00, 1.1), (p(9, 5), 1.1, 1.1, 1.1), (p(9, 10), 1.1, 1.1, 1.1), (p(9, 15), 1.25, 1.2, 1.21)]
s = ex.calculer_signal(large, 5, jour, p(9, 30), cfg)["signal"]
assert s["plafonne"] and abs(s["r"] - 1.21 * 0.01) < 1e-9
# 6. range incomplet (bougie manquante)
assert "incomplet" in ex.calculer_signal(bougies[1:], 5, jour, p(9, 30), cfg)["statut"]
# 7. aucune cassure après 17:30
calme = bougies[:4] + [(p(17, 30), 1.1050, 1.1000, 1.1040)]
assert ex.calculer_signal(calme, 5, jour, p(17, 45), cfg)["statut"] == "aucune cassure"

# 7a. plafond du stop en pips : range de 40 pips, milieu à 20 pips -> stop rapproché à 15 pips
grand = [(p(9, 0), 1.1020, 1.0980, 1.1000), (p(9, 5), 1.1010, 1.0990, 1.1000), (p(9, 10), 1.1010, 1.0990, 1.1000),
         (p(9, 15), 1.1025, 1.1005, 1.1022)]
s15 = ex.calculer_signal(grand, 5, jour, p(9, 25), dict(cfg, stop_max_pips=15), 0.0001)["signal"]
assert abs(s15["r"] - 0.0015) < 1e-9 and abs(s15["stop"] - 1.1007) < 1e-9 and abs(s15["tp2"] - 1.1052) < 1e-9 and s15["plafonne"]
s_sans = ex.calculer_signal(grand, 5, jour, p(9, 25), dict(cfg, stop_max_pips=None), 0.0001)["signal"]
assert abs(s_sans["r"] - 0.0022) < 1e-9                       # sans plafond : milieu du range (1.1000)
s_large = ex.calculer_signal(grand, 5, jour, p(9, 25), dict(cfg, stop_max_pips=50), 0.0001)["signal"]
assert abs(s_large["r"] - 0.0022) < 1e-9                      # plafond plus large que le range : rien ne change
assert abs(ex.calculer_signal(grand, 5, jour, p(9, 25), dict(cfg, stop_max_pips=15))["signal"]["r"] - 0.0022) < 1e-9  # sans pip : ignoré

# 7b. plusieurs trades dans la journée : retour dans le range obligatoire avant une nouvelle cassure
un = dict(cfg, trades_max_par_marche=1, reprise_immediate=False)
trois = dict(cfg, trades_max_par_marche=3, reprise_immediate=False)
journee = bougies[:5] + [(p(9, 25), 1.1031, 1.0995, 1.1000),   # ACHAT à 09:25 puis stop (1.1000) touché
                         (p(9, 30), 1.1015, 1.1002, 1.1012),   # clôture au-dessus du range : PAS de nouveau signal (pas revenu dedans)
                         (p(9, 35), 1.1012, 1.0998, 1.1005),   # clôture dans le range : réarmé
                         (p(9, 40), 1.1001, 1.0980, 1.0985)]   # clôture sous le bas : VENTE
r1 = ex.calculer_signal(journee, 5, jour, p(10, 0), un)
assert len(r1["signaux"]) == 1 and r1["signal"]["resultat"] == "stop"          # réglage 1 : un seul trade
r3 = ex.calculer_signal(journee, 5, jour, p(10, 0), trois)
assert len(r3["signaux"]) == 2, r3["signaux"]
assert r3["signaux"][0]["resultat"] == "stop" and r3["signal"]["sens"] == -1 and r3["signal"]["heure"] == p(9, 45)
# sans retour dans le range, pas de 2e signal
sans_retour = journee[:7] + [(p(9, 35), 1.1020, 1.1011, 1.1015), (p(9, 40), 1.1001, 1.0980, 1.0985)]
assert len(ex.calculer_signal(sans_retour, 5, jour, p(10, 0), trois)["signaux"]) == 1
# un trade en cours bloque toute nouvelle cassure
encours = bougies[:5] + [(p(9, 25), 1.1031, 1.1015, 1.1028), (p(9, 30), 1.1012, 1.1003, 1.1005), (p(9, 35), 1.1025, 1.1004, 1.1022)]
r = ex.calculer_signal(encours, 5, jour, p(9, 45), trois)
assert len(r["signaux"]) == 1 and r["signal"]["resultat"] is None
# objectif TP1 : le trade est fini dès TP1
r = ex.calculer_signal(bougies, 5, jour, p(9, 40), dict(trois, objectif="TP1"))
assert r["signaux"][0]["resultat"] == "tp1"

# 7b2. reprise immédiate : après TP2, nouveau trade dès la bougie suivante si le prix est encore hors du range
apres_tp = bougies[:5] + [(p(9, 25), 1.1062, 1.1018, 1.1058),   # TP2 (1.1060) touché
                          (p(9, 30), 1.1075, 1.1055, 1.1070)]   # toujours au-dessus du range : nouvel ACHAT à 09:35
sans = ex.calculer_signal(apres_tp, 5, jour, p(9, 40), dict(cfg, trades_max_par_marche=3, reprise_immediate=False), 0.0001)
avec = ex.calculer_signal(apres_tp, 5, jour, p(9, 40), dict(cfg, trades_max_par_marche=3, reprise_immediate=True, stop_max_pips=18), 0.0001)
assert len(sans["signaux"]) == 1
assert len(avec["signaux"]) == 2 and avec["signal"]["heure"] == p(9, 35) and avec["signal"]["entree"] == 1.1070
assert abs(avec["signal"]["r"] - 0.0018) < 1e-9          # loin du range : stop plafonné à 18 pips
# la bougie qui touche le stop ne relance pas elle-même un trade : c'est la suivante
apres_stop = bougies[:5] + [(p(9, 25), 1.1022, 1.0985, 1.0988), (p(9, 30), 1.0990, 1.0975, 1.0980)]
r = ex.calculer_signal(apres_stop, 5, jour, p(9, 40), dict(cfg, trades_max_par_marche=3, reprise_immediate=True), 0.0001)
assert [x["sens"] for x in r["signaux"]] == [1, -1] and r["signal"]["heure"] == p(9, 35)
# trades_max_par_marche reste respecté
assert len(ex.calculer_signal(apres_tp, 5, jour, p(9, 40), dict(cfg, trades_max_par_marche=1, reprise_immediate=True), 0.0001)["signaux"]) == 1

# 7c. backtest : rejouer une journée gagnante et une perdante, spread déduit
cb = dict(cfg, trades_max_par_marche=1, objectif="TP2", stop_max_pips=None, stop_min_pips=5, spread_max_pct_du_stop=25,
          risque_par_trade_pct=100, risque_max_par_trade_euros=10)
jour2 = jour + timedelta(days=1)
q = lambda h, m: jour2.replace(hour=h, minute=m)
perdante = [(q(9, 0), 1.1010, 1.0995, 1.1000), (q(9, 5), 1.1005, 1.0990, 1.1002), (q(9, 10), 1.1008, 1.0996, 1.1004),
            (q(9, 15), 1.1022, 1.1005, 1.1020), (q(9, 20), 1.1021, 1.0995, 1.0999)]
gagnante = bougies[:5] + [(p(9, 25), 1.1065, 1.1015, 1.1060)]
tr = ex.rejouer([(jour, gagnante), (jour2, perdante)], 5, cb, 0.0001, 0.0001, 0.1, 1000)
assert len(tr) == 2
assert abs(tr[0][2] - (2 - 0.05)) < 1e-9 and abs(tr[0][3] - (2 - 0.05) * 20 * 0.1) < 1e-9   # +2R - spread (1 pip / 20 pips)
assert abs(tr[1][2] - (-1 - 0.05)) < 1e-9
st = ex.stats_trades(tr)
assert st["n"] == 2 and st["gagnants"] == 1 and st["pire_serie"] == 1
# budget trop petit pour le stop : trade sauté
assert ex.rejouer([(jour, gagnante)], 5, dict(cb, risque_max_par_trade_euros=1), 0.0001, 0.0001, 0.1, 1000) == []
# marge trop juste pour 2 ordres : un seul ordre vers TP2, même avec l'objectif TP1+TP2
tp1tp2 = dict(cb, objectif="TP1+TP2")
assert abs(ex.rejouer([(jour, gagnante)], 5, tp1tp2, 0.0001, 0.0001, 0.1, 1000)[0][2] - (1.5 - 0.05)) < 1e-9
assert abs(ex.rejouer([(jour, gagnante)], 5, tp1tp2, 0.0001, 0.0001, 0.1, 1000, peut_couper=False)[0][2] - (2 - 0.05)) < 1e-9
# spread trop large : sauté
assert ex.rejouer([(jour, gagnante)], 5, cb, 0.0001, 0.0006, 0.1, 1000) == []

# 7d. score d'une cassure (0 à 5)
sg = {"sens": 1, "entree": 1.1020, "r": 0.0010, "heure": p(9, 25)}
sc, crit = ex.score_signal(sg, 1.1010, 1.0990, 1.1000, [0.0020] * 10, 0.0001)
assert sc == 5, crit                                    # range normal, spread 10 % du stop, au-dessus de l'ouverture, +10 pips = 50 %, 9h25
sc, crit = ex.score_signal(dict(sg, heure=p(14, 0)), 1.1010, 1.0990, 1.1030, [0.0080] * 10, 0.0003)
assert sc == 1 and dict(crit)["cassure franche"] and not dict(crit)["range normal"] and not dict(crit)["sens de la journée"]
assert not dict(ex.score_signal(sg, 1.1010, 1.0990, 1.1000, [], 0.0001)[1])["range normal"]   # pas d'historique : pas de point
# backtest avec score : la cassure faible est ignorée
faible = bougies[:5] + [(p(9, 25), 1.1065, 1.1015, 1.1060)]   # entrée 1.1020 = 10 pips au-dessus d'un range de 20 : franche
hist = [(jour - timedelta(days=k), [(x[0] - timedelta(days=k),) + tuple(x[1:]) for x in bougies[:3]]) for k in range(10, 0, -1)]
avec_score = dict(cb, score_min=5)
assert len(ex.rejouer(hist + [(jour, faible)], 5, avec_score, 0.0001, 0.0001, 0.1, 1000)) == 1
assert len(ex.rejouer(hist + [(jour, faible)], 5, dict(cb, score_min=5), 0.0001, 0.0004, 0.1, 1000)) == 0   # spread 20 % du stop

# 8. taille de position : EURUSD, 1 lot = 10 USD par pip (tick 0.00001 = 1 USD), stop 20 pips, risque 50 -> 0.25 lot
assert ex.taille_position(50, 0.0020, 0.00001, 1.0, 0.01, 0.01, 100) == 0.25
assert ex.taille_position(1, 0.0020, 0.00001, 1.0, 0.01, 0.01, 100) == 0.0      # trop petit
assert ex.taille_position(10**9, 0.0020, 0.00001, 1.0, 0.01, 0.01, 100) == 100   # plafonné au maximum
assert ex.taille_position(37, 0.0020, 0.00001, 1.0, 0.01, 0.01, 100) == 0.18    # arrondi vers le bas

# 9. contrôles
s = ex.calculer_signal(bougies, 5, jour, p(9, 26), cfg)["signal"]
pip = 0.0001
ok = lambda **k: ex.controles(s, k.get("prix", 1.1021), k.get("spread", 0.00002), pip, k.get("now", p(9, 26)), dict(cfg, **k.get("c", {})),
                             k.get("deja", False), k.get("n", 0), k.get("perte", 0), k.get("reel", False))
assert ok() == [], ok()
assert any("RÉEL" in x for x in ok(reel=True, c={"compte_reel_autorise": False}))
assert ok(reel=True, c={"compte_reel_autorise": True}) == []
assert any("déjà une position" in x for x in ok(deja=True))
assert any("trades_max_jour" in x for x in ok(n=2, c={"trades_max_jour": 2}))
assert any("stop de la journée" in x for x in ok(perte=5))
assert ok(perte=4.99) == []
assert any("trop ancien" in x for x in ok(now=p(9, 40)))
assert any("trop éloigné" in x for x in ok(prix=1.1030))
assert any("spread" in x for x in ok(spread=0.0006))
assert any("trop serré" in x for x in ok(c={"stop_min_pips": 25}))
open(ex.FICHIER_STOP, "w").close()
try:
    assert any("arrêt d'urgence" in x for x in ok())
finally:
    os.remove(ex.FICHIER_STOP)

# 10. budget de la journée : 5 € au total, 2,5 € max par trade, 0,5 % du solde
c5 = dict(cfg, perte_max_jour_euros=5, risque_max_par_trade_euros=2.5, risque_par_trade_pct=0.5)
assert ex.risque_autorise(10000, c5, 0, 0) == 2.5          # plafonné à 2,5 € par trade
assert ex.risque_autorise(200, c5, 0, 0) == 1.0            # 0,5 % de 200 €
assert ex.risque_autorise(10000, c5, 3, 0) == 2.0          # déjà perdu 3 € : il reste 2 €
assert ex.risque_autorise(10000, c5, 2.5, 2.5) == 0.0      # 2,5 perdus + 2,5 en jeu : plus rien
assert ex.risque_autorise(10000, c5, 6, 0) == 0.0
assert ex.risque_autorise(10000, dict(c5, risque_max_par_trade_euros=None), 0, 0) == 5   # sans plafond : budget du jour
# stop de la journée par agent : 2 € pour cet agent, compte à 5 €
ca = dict(c5, perte_max_jour_agent_euros=2)
assert ex.risque_autorise(10000, ca, 0, 0) == 2.0                 # le stop de l'agent est le plus petit
assert ex.risque_autorise(10000, ca, 1, 0, 1, 0) == 1.0           # l'agent a déjà perdu 1 €
assert ex.risque_autorise(10000, ca, 4, 0, 0, 0) == 1.0           # l'autre agent a perdu 4 € : le compte limite
assert ex.risque_autorise(10000, ca, 0.5, 1.5, 0.5, 1.5) == 0.0   # agent : 0,5 perdu + 1,5 en jeu = 2
assert any("de cet agent" in x for x in ex.controles(s, 1.1021, 0.00002, pip, p(9, 26), ca, False, 0, 2, False, 2))
assert ex.controles(s, 1.1021, 0.00002, pip, p(9, 26), ca, False, 0, 1.9, False, 1.9) == []
# règles par marché
assert ex.config_symbole(cfg, "EURJPY.pro")["stop_min_pips"] == 6 and ex.config_symbole(cfg, "EURUSD.pro")["stop_min_pips"] == 10
try:  # une règle du compte ne peut pas être changée par un agent
    ex.config_symbole(dict(cfg, symboles={"EURUSD.pro": {"unite_minutes": 5, "perte_max_jour_euros": 50}}), "EURUSD.pro")
    raise AssertionError("aurait dû refuser")
except SystemExit as e:
    assert "règle du compte" in str(e)

# 11. résultat en R pour le rapport (stop -1R, TP1 +1R, TP2 +2R)
base = {"sens": 1, "entree": 1.1020, "r": 0.0020}
R = lambda res, t1, dernier, obj: ex.resultat_r(dict(base, resultat=res, tp1_touche=t1), dernier, obj)
assert R("stop", False, 1.10, "TP1+TP2") == -1 and R("stop", False, 1.10, "TP1") == -1
assert R("stop", True, 1.10, "TP1+TP2") == 0 and R("stop", True, 1.10, "TP1") == 1 and R("stop", True, 1.10, "TP2") == -1
assert R("tp2", True, 1.11, "TP1+TP2") == 1.5 and R("tp2", True, 1.11, "TP2") == 2
assert abs(R(None, False, 1.1030, "TP1+TP2") - 0.5) < 1e-9          # encore ouvert, +0,5R
assert abs(R(None, True, 1.1050, "TP1+TP2") - 1.25) < 1e-9          # moitié à TP1 (+1R), moitié à +1,5R

# 12. heure de Paris (heure d'été / d'hiver)
from datetime import timezone
assert ex.paris(datetime(2026, 7, 1, 7, 0, tzinfo=timezone.utc)).hour == 9
assert ex.paris(datetime(2026, 11, 5, 8, 0, tzinfo=timezone.utc)).hour == 9
print("Tous les tests passent.")
