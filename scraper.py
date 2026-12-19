import json
import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.ffvbbeach.org/ffvbapp/resu/vbspo_calendrier.php"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "fr-FR,fr;q=0.9",
    "Referer": "https://www.ffvbbeach.org/",
}
EQUIPES = [
    {
        "nom": "Volley Équipe SM-DEP",
        "ics": "calendrier_SM-DEP.ics",
        "json": "matches_SM-DEP.json",
        "params": {
            "saison": "2026/2027",
            "codent": "PTIDF95",
            "poule": "ARO",
            "calend": "COMPLET",
            "equipe": "5",
        },
    },
    {
        "nom": "Volley Équipe SF-TAV",
        "ics": "calendrier_SF-TAV.ics",
        "json": "matches_SF-TAV.json",
        "params": {
            "saison": "2026/2027",
            "codent": "PTIDF95",
            "poule": "ARG",
            "calend": "COMPLET",
            "equipe": "2",
        },
    },
    {
        "nom": "Volley Équipe SF-DEP",
        "ics": "calendrier_SF-DEP.ics",
        "json": "matches_SF-DEP.json",
        "params": {
            "saison": "2026/2027",
            "codent": "PTIDF95",
            "poule": "ARG",
            "calend": "COMPLET",
            "equipe": "7",
        },
    },
    {
        "nom": "Volley Équipe M18G",
        "ics": "calendrier_M18G.ics",
        "json": "matches_M18G.json",
        "params": {
            "saison": "2026/2027",
            "codent": "PTIDF95",
            "poule": "CNI",
            "calend": "COMPLET",
            "equipe": "5",
        },
    },
]

VTIMEZONE = [
    "BEGIN:VTIMEZONE",
    "TZID:Europe/Paris",
    "BEGIN:DAYLIGHT",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0200",
    "TZNAME:CEST",
    "DTSTART:19700329T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
    "END:DAYLIGHT",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:+0200",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "DTSTART:19701025T030000",
    "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
    "END:STANDARD",
    "END:VTIMEZONE",
]


def scrap_matches(params):
    try:
        resp = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"Erreur réseau : {e}")
        return []
    resp.encoding = "iso-8859-1"

    soup = BeautifulSoup(resp.text, "html.parser")
    matches = []

    # Chaque ligne de match a ce bgcolor précis dans le HTML du site.
    for row in soup.find_all("tr", bgcolor="#EEEEF8"):
        cells = row.find_all("td")
        if len(cells) < 8:
            continue  # ligne incomplète, on ignore

        code = cells[0].get_text(strip=True)
        date_str = cells[1].get_text(strip=True)
        heure = cells[2].get_text(strip=True)
        domicile = cells[3].get_text(strip=True)
        exterieur = cells[5].get_text(strip=True)
        score_dom = cells[6].get_text(strip=True)

        if "xxxxx" in (domicile.lower(), exterieur.lower()) or "" in (domicile, exterieur):
            continue  # journée d'exemption, pas un vrai match

        if score_dom:
            # Match déjà joué : le site affiche le score à la place de la salle.
            score_ext = cells[7].get_text(strip=True)
            score = f"{score_dom}-{score_ext}"
            salle = ""
        else:
            score = ""
            salle = cells[7].get_text(strip=True)

        try:
            date = datetime.datetime.strptime(date_str, "%d/%m/%y")
        except ValueError:
            continue  # format de date inattendu, on ignore la ligne

        matches.append(
            {
                "code": code,
                "date": date.strftime("%Y-%m-%d"),
                "heure": heure,
                "domicile": domicile,
                "exterieur": exterieur,
                "salle": salle,
                "score": score,
            }
        )

    return matches


def load_cache(path: Path) -> dict:
    """Charge l'ancien fichier JSON (s'il existe) dans un dict indexé par code."""
    if not path.exists():
        return {}
    anciens = json.loads(path.read_text(encoding="utf-8"))
    return {m["code"]: m for m in anciens}


def figer_si_joue(matches: list[dict], anciens: dict) -> None:
    """Une fois un match joué, on ne garde plus que les infos déjà connues
    (salle, heure...) : seul le score est mis à jour."""
    for m in matches:
        if m["score"] and m["code"] in anciens:
            ancien = anciens[m["code"]]
            score_nouveau = m["score"]
            m.update(ancien)
            m["score"] = score_nouveau


def save_cache(matches: list[dict], path: Path) -> None:
    path.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")


def ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", " ")
    )


def save_ics(matches: list[dict], path: Path, nom: str = "Volley") -> None:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Volley FFVB//FR",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{ics_escape(nom)}",
        "X-WR-TIMEZONE:Europe/Paris",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    lines += VTIMEZONE

    for m in matches:
        heure = m["heure"].replace("H", ":").replace("h", ":")
        try:
            debut = datetime.datetime.strptime(f"{m['date']} {heure}", "%Y-%m-%d %H:%M")
        except ValueError:
            continue  # heure absente ou illisible, on ignore le match
        fin = debut + datetime.timedelta(hours=2)

        details = [
            f"{m['domicile']} vs {m['exterieur']}",
            f"Date : {debut:%d/%m/%Y} à {debut:%H:%M}",
        ]
        if m["score"]:
            details.append(f"Score : {m['score']}")
        if m["salle"]:
            details.append(f"Salle : {m['salle']}")
        details.append(f"Match n° {m['code']}")

        description = "\\n".join(ics_escape(ligne) for ligne in details)

        lines += [
            "BEGIN:VEVENT",
            f"UID:{m['code']}@ffvb",
            # DTSTAMP fixe : évite un commit quotidien inutile
            "DTSTAMP:20260101T000000Z",
            f"DTSTART;TZID=Europe/Paris:{debut:%Y%m%dT%H%M%S}",
            f"DTEND;TZID=Europe/Paris:{fin:%Y%m%dT%H%M%S}",
            f"SUMMARY:Match 🏐\\n{ics_escape(m['domicile'] + ' - ' + m['exterieur'])}",
            f"LOCATION:{ics_escape(m['salle'])}",
            f"DESCRIPTION:{description}",
            "END:VEVENT",
        ]

    lines.append("END:VCALENDAR")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


if __name__ == "__main__":
    erreur = False
    for eq in EQUIPES:
        matches = scrap_matches(eq["params"])
        print(f"{eq['nom']} : {len(matches)} matchs trouvés.")
        if not matches:
            print(f"{eq['nom']} : 0 match, fichiers conservés.")
            erreur = True
            continue

        anciens = load_cache(Path(eq["json"]))
        figer_si_joue(matches, anciens)

        save_cache(matches, Path(eq["json"]))
        save_ics(matches, Path(eq["ics"]), eq["nom"])
    if erreur:
        raise SystemExit(1)
