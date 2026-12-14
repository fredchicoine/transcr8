"""Détecte quand une personne se nomme au micro (« Bonjour, Marie Côté, du CHUM… »).

Prudence avant tout : seule une présentation explicite, au début de la prise de parole et avec un
nom propre en majuscules, est retenue. Dans le doute, on ne renomme pas : l'opérateur le peut toujours.
Les mots-clés sont insensibles à la casse grâce à (?i:…) ; les noms, eux, doivent avoir une majuscule.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_CAP = r"[A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ][\w'’\-]*"
# Particule seulement juste après le prénom (« Jean de la Fontaine ») : « Marie Côté de Pfizer »
# garde ainsi « de Pfizer » pour l'organisation.
_PART = r"(?:de\s+la|de|van\s+der|van|von|da|di|del|le|la|ben|bin|al)"
NAME1 = rf"(?P<name>{_CAP}(?:\s+(?:{_PART}\s+)?{_CAP}(?:\s+{_CAP}){{0,2}})?)"   # « Marie » ou « Marie Côté »
NAME2 = rf"(?P<name>{_CAP}\s+(?:{_PART}\s+)?{_CAP}(?:\s+{_CAP}){{0,2}})"      # prénom + nom obligatoires
_ORG_LINK = r"(?i:de\s+la|de\s+l['’]|du|des|de|d['’]|chez|à\s+la|à\s+l['’]|au|aux|à|from|with|at|of)"
_ORG_BODY = (rf"\s*,?\s*(?i:je\s+(?:suis|travaille)\s+|j['’]arrive\s+|I\s+(?:am|work)\s+|I['’]m\s+)?"
       rf"(?:(?i:an?\s+|the\s+|une?\s+)?(?P<role>[a-zà-ÿ][\w'’\-]*(?:\s+[a-zà-ÿ][\w'’\-]*){{0,3}}?)\s+)?"
       rf"{_ORG_LINK}\s*(?P<org>[^,.;!?]{{2,60}})")
ORG = rf"(?:{_ORG_BODY})?"
_GREET = (r"(?i:bonjour|bonsoir|allô|allo|salut|oui|merci|alors|donc|euh|hum|hi|hello|yes|so|um|uh|"
          r"thanks?(?:\s+you)?|good\s+(?:morning|afternoon|evening))")

_PATTERNS = [
    rf"(?i:je\s+m['’]appelle)\s+{NAME1}{ORG}",
    rf"(?i:mon\s+nom\s+(?:est|c['’]est))\s+{NAME1}{ORG}",
    rf"(?i:moi\s*,?\s+c['’]est)\s+{NAME1}{ORG}",
    rf"(?i:je\s+suis)\s+{NAME2}{ORG}",
    rf"(?i:my\s+name\s+is|my\s+name['’]s)\s+{NAME1}{ORG}",
    rf"(?i:I['’]m|I\s+am|this\s+is)\s+{NAME2}{ORG}",
]
_RX = [re.compile(p) for p in _PATTERNS]
# « Bonjour, Marie Côté, du CHUM. » / « Hi, John Smith from Pfizer. » (organisation obligatoire)
_RX_GREETING = re.compile(rf"^(?:{_GREET}\b[\s,!.]*)+{NAME2}{_ORG_BODY}")
_LEAD = re.compile(rf"^(?:{_GREET}\b[\s,!.]*)*")
_TITLES = re.compile(r"\b(?:Dr\.?|Dre|Docteure?|Doctor|Pr\.?|Prof\.?|Professeure?|Professor|Me|Mme|Mlle|M\.|"
                     r"Mr\.?|Mrs\.?|Ms\.?|Madame|Monsieur)\s+")
# Mots en majuscule qui ne sont pas des noms (début de phrase, titres, adjectifs).
_NOT_NAMES = {
    "content", "contente", "heureux", "heureuse", "désolé", "désolée", "sorry", "sure", "happy", "glad",
    "here", "ici", "pas", "not", "the", "un", "une", "le", "la", "les", "très", "vraiment", "just", "also",
    "aussi", "curieux", "curieuse", "étudiant", "étudiante", "student", "résident", "résidente", "nurse",
    "médecin", "infirmière", "infirmier", "pharmacien", "pharmacienne", "membre", "member", "responsable",
    "directeur", "directrice", "director", "président", "présidente", "president", "chef", "head",
    "going", "wondering", "curious", "interested", "d'accord", "okay", "ok", "là", "en", "dans", "with",
}


@dataclass
class Intro:
    name: str
    organization: str = ""
    role: str = ""


def _clean_org(org: str) -> str:
    org = re.split(r"\s+(?:et|and|je|j['’]|I|my|ma|mon|qui|who|pour|for|où|where)\b", org.strip())[0]
    org = org.strip(" ,.'’")
    # « de la salle », « de loin », « à Montréal depuis » : pas une organisation sans majuscule ou sigle
    return org if org and re.match(r"[A-ZÀ-Ü0-9]", org) else ""


def find_intro(text: str, window: int = 180) -> Intro | None:
    """Retourne le nom (et l'organisation) si le texte commence par une présentation explicite."""
    head = _TITLES.sub("", " ".join(text.split())[:window])
    body = _LEAD.sub("", head)
    found = None
    for rx in _RX:
        m = rx.search(body)
        if m and m.start() <= 30:            # au tout début de la prise de parole
            found = m
            break
    greeting = False
    if found is None:
        found = _RX_GREETING.search(head)
        greeting = True
    if found is None:
        return None
    name = found.group("name").strip(" ,.'’")
    words = name.split()
    if any(w.lower() in _NOT_NAMES for w in words if w[:1].isupper()):
        return None
    org = _clean_org(found.groupdict().get("org") or "")
    if greeting and not org:     # « Bonjour Julie Bélanger, merci… » s'adresse peut-être à la conférencière
        return None
    role = (found.groupdict().get("role") or "").strip() if org else ""
    if role.lower() in _NOT_NAMES - {"médecin", "infirmière", "infirmier", "pharmacien", "pharmacienne",
                                      "nurse", "student", "étudiant", "étudiante", "directeur", "directrice",
                                      "director", "président", "présidente", "president", "responsable"}:
        role = ""
    return Intro(name, org, role)
