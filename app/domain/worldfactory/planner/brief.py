"""Prompt -> brief (M7, D034): what the approved generator will build.

A brief is validated by `brief.schema.json` whoever wrote it (the local
interpreter or a model through the gateway). It only holds what the fictional
village generator (generators/greybox.py) supports; anything else the prompt
asks for is listed in `unsupported`, so the studio can say it plainly.
"""

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import protocol
from app.domain.worldfactory.models import World

FIXED = ("Rue unique nord–sud sur un terrain plat de 100 × 100 m ; café avec porte, lanterne "
         "et fontaine jouables toujours présents")
CAPABILITIES = {
    "building_count": "3 à 8 bâtiments, des deux côtés de la rue",
    "floors": "1 à 6 étages (3 m par étage)",
    "roof": "toits à deux pans, plats, ou mélangés",
    "palette": "enduits ocre, crème, rose, gris, ou brique",
    "time_of_day": "matin, après-midi ou coucher de soleil",
}
DEFAULT = {"building_count": 5, "floors": {"min": 2, "max": 4}, "roof": "gable",
           "palette": ["cream", "ochre"], "time_of_day": "afternoon"}

NUMBERS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
           "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12,
           "quinze": 15, "vingt": 20, "trente": 30, "cinquante": 50, "cent": 100}
NUM = r"(\d{1,3}|" + "|".join(NUMBERS) + r")"
COLOURS = {
    "ochre": ("ocre", "jaune", "orange"),
    "cream": ("creme", "beige", "blanc", "blanche", "clair"),
    "rose": ("rose", "saumon"),
    "grey": ("gris", "grise", "beton", "anthracite"),
    "brick": ("brique", "rouge"),
}
# Things the prompt may ask that the generator cannot build (honest list).
UNSUPPORTED = {
    "mer": "la mer", "plage": "une plage", "port": "un port", "riviere": "une rivière",
    "fleuve": "un fleuve", "lac": "un lac", "canal": "un canal", "montagne": "des montagnes",
    "colline": "des collines", "foret": "une forêt", "arbre": "des arbres",
    "jardin": "des jardins", "parc": "un parc", "neige": "la neige", "hiver": "l'hiver",
    "pluie": "la pluie", "brouillard": "le brouillard", "nuit": "la nuit",
    "nocturne": "une scène nocturne", "chateau": "un château", "eglise": "une église",
    "cathedrale": "une cathédrale", "tour": "une tour", "pont": "un pont",
    "gratte-ciel": "des gratte-ciel", "voiture": "des voitures", "habitant": "des habitants",
    "personnage": "des personnages", "foule": "une foule", "marche": "un marché",
    "metro": "un métro", "gare": "une gare", "statue": "une statue",
}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _number(token: str) -> int:
    return int(token) if token.isdigit() else NUMBERS[token]


def interpret_local(prompt: str) -> dict:
    """Deterministic French keyword interpreter: free, offline, explainable."""
    text = _plain(prompt)
    brief = {**DEFAULT, "floors": dict(DEFAULT["floors"]), "palette": list(DEFAULT["palette"]),
             "unsupported": [], "assumptions": []}
    found = []

    match = re.search(NUM + r"\s+(?:petites?\s+|grandes?\s+|vieilles?\s+|hautes?\s+)?"
                      r"(maisons?|batiments?|immeubles?|edifices?|bâtisses?)", text)
    if match:
        asked = _number(match.group(1))
        brief["building_count"] = max(3, min(8, asked))
        found.append("nombre de bâtiments")
        if asked != brief["building_count"]:
            brief["unsupported"].append(
                f"{asked} bâtiments demandés : {brief['building_count']} construits "
                "(de 3 à 8 possibles)")
    else:
        brief["assumptions"].append("Nombre de bâtiments non précisé : 5")

    match = re.search(NUM + r"\s+etages?", text)
    if match:
        asked = _number(match.group(1))
        floors = max(1, min(6, asked))
        brief["floors"] = {"min": floors, "max": floors}
        found.append("étages")
        if asked != floors:
            brief["unsupported"].append(f"{asked} étages demandés : {floors} au maximum")
    elif re.search(r"\b(petites?|basses?|bas|plain-pied)\b", text):
        brief["floors"] = {"min": 1, "max": 2}
        found.append("bâtiments bas")
    elif re.search(r"\b(hauts?|hautes?|grands?\s+immeubles?|immeubles?)\b", text):
        brief["floors"] = {"min": 4, "max": 6}
        found.append("bâtiments hauts")
    else:
        brief["assumptions"].append("Hauteur non précisée : 2 à 4 étages")

    flat = bool(re.search(r"toits?[- ](plats?|terrasses?)", text))
    sloped = bool(re.search(r"toits?\s+(en\s+pente|a\s+deux\s+pans|pentus?|de\s+tuiles?|"
                            r"pointus?)|tuiles?", text))
    if flat and sloped:
        brief["roof"] = "mixed"
    elif flat:
        brief["roof"] = "flat"
    elif sloped:
        brief["roof"] = "gable"
    if flat or sloped:
        found.append("toits")

    colours = [key for key, words in COLOURS.items()
               if any(re.search(rf"\b{w}s?\b", text) for w in words)]
    if colours:
        brief["palette"] = colours[:4]
        found.append("couleurs")
    else:
        brief["assumptions"].append("Couleurs non précisées : crème et ocre")

    if re.search(r"\b(matin|aube|lever du soleil|matinal)", text):
        brief["time_of_day"] = "morning"
        found.append("matin")
    elif re.search(r"\b(coucher|soir|crepuscule|couchant)", text):
        brief["time_of_day"] = "sunset"
        found.append("coucher de soleil")
    if re.search(r"\b(nuit|nocturne)", text):
        brief["time_of_day"] = "sunset"
        brief["assumptions"].append("Nuit non gérée : coucher de soleil à la place")

    for word, label in UNSUPPORTED.items():
        if re.search(rf"\b{re.escape(word)}s?\b", text) and len(brief["unsupported"]) < 10:
            brief["unsupported"].append(f"{label[0].upper()}{label[1:]} : pas encore géré "
                                        "par le générateur")
    brief["assumptions"].append(FIXED)
    brief["summary"] = summarize(brief) + (
        f" (mots-clés reconnus : {', '.join(found)})" if found else
        " (aucun mot-clé reconnu : valeurs par défaut)")
    brief["summary"] = brief["summary"][:400]
    brief["assumptions"] = brief["assumptions"][:10]
    return brief


ROOF_FR = {"gable": "toits à deux pans", "flat": "toits plats", "mixed": "toits mélangés"}
TIME_FR = {"morning": "le matin", "afternoon": "l'après-midi", "sunset": "au coucher du soleil"}
COLOUR_FR = {"ochre": "ocre", "cream": "crème", "rose": "rose", "grey": "gris", "brick": "brique"}


def summarize(brief: dict) -> str:
    floors = brief["floors"]
    height = (f"{floors['min']} étage(s)" if floors["min"] == floors["max"]
              else f"{floors['min']} à {floors['max']} étages")
    return (f"{brief['building_count']} bâtiments de {height}, {ROOF_FR[brief['roof']]}, "
            f"enduits {', '.join(COLOUR_FR[c] for c in brief['palette'])}, "
            f"{TIME_FR[brief['time_of_day']]}")


def validate(brief: dict) -> dict:
    """Schema plus the cross-field rule; returns the brief (raises ProtocolError)."""
    protocol.validate("brief", brief)
    if brief["floors"]["min"] > brief["floors"]["max"]:
        raise protocol.ProtocolError("floors.min must not exceed floors.max")
    return brief


def to_params(brief: dict) -> dict:
    """Generator parameters (greybox.layout and stages) from a validated brief."""
    return {"building_count": brief["building_count"], "floors": dict(brief["floors"]),
            "roof": brief["roof"], "palette": list(brief["palette"]),
            "time_of_day": brief["time_of_day"]}


async def brief_params(db: AsyncSession, ctx) -> dict | None:
    """Generator params of the world's interpreted brief, None for the M1 fixture."""
    world = (await db.execute(select(World).where(
        World.id == ctx.world_id, World.tenant_id == ctx.tenant_id))).scalar_one_or_none()
    brief = (world.brief or {}) if world else {}
    return brief.get("params") if brief.get("interpreted") else None
