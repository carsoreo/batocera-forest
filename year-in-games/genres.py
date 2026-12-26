"""What kind of game it is. The menu's lists get their genres from many places and in many words ("Shoot'em up / Vertical", "Race, Driving", "Jeu de
rôle"): here they are one of a few families. Another word for one belongs into this table, and nothing else has to change."""

import re
import unicodedata
from typing import NamedTuple


class Family(NamedTuple):
    key: str
    label: str  # as the show says it
    words: str  # a genre with one of these in it is of this family; small letters, no accents


# the first one that fits. The words are English, French, German, Spanish, Italian and Portuguese, as the scrapers write
# them
ALL = (
    Family(
        "racing",
        "Racing",
        r"rac(e|es|ing)\b|driv|\bkart|motorc|course|conduite|renn|fahr|carrera|conduc|\bcorse|guida|corrida",
    ),
    Family("sports", "Sports", r"\bsport|soccer|football|tennis|\bgolf|fishing|hunting|peche|deporte|desporto|esporte"),
    Family(
        "fighting", "Fighting", r"fight|beat ?'?em|versus|combat|kampf|prugel|lucha|pelea|picchiaduro|\bluta|\bboxing"
    ),
    Family("platform", "Platform", r"platt?form|plateforme|plataforma|piattaform|jump ?('?n'?|&|and|und) ?run"),
    Family(
        "shooter",
        "Shooters",
        r"shoot|\b[ft]ps\b|\b[ft]pv\b|(1st|3rd|first|third).?pers|light ?gun|run and gun|\btir\b|schie(ss|\u00df)|baller|dispar|\btiros?\b|sparatutto",
    ),
    Family(
        "role",
        "Role-playing",
        r"role.?play|\brpg\b|\bmmo|jeux? de role|rollenspiel|juegos? de rol|gio(co|chi) di ruolo|interpretac",
    ),
    Family("quest", "Adventure", r"adventure|aventur|avventur|abenteuer|survival|visual novel|interactive movie"),
    Family("music", "Music", r"music|musi[kq]|rhythm|rythm|ritmo|\bdanc|\btanz|\bbaile|\bballo"),
    Family(
        "puzzle",
        "Puzzles",
        r"puzzle|puzle|thinking|reflexion|denk|ratsel|knobel|rompicapo|quebra|playing card|cartes|karten|\bcartas|carte\b|casino|asiati|mahjong|othello",
    ),
    Family(
        "party",
        "Party",
        r"\bparty|casual gam|board ?game|\bquiz|societe|brettspiel|de mesa|da tavolo|tabuleiro|multi-?games",
    ),
    Family("arcade", "Arcade", r"arcade|breakout|casse.?brique|pinball|flipper|labyrinth"),
    Family("strategy", "Strategy", r"strateg|estrateg|tactic|taktik"),
    Family("sim", "Simulation", r"simulat|simulac|simulaz|management|life sim"),
    Family("action", "Action", r"action|accion|azione|acao|geschick|\badresse"),
)
LABELS = {f.key: f.label for f in ALL}
_WORDS = {f.key: re.compile(f.words) for f in ALL}


def plain(text):
    """small letters without accents"""
    return "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c)).lower()


def family(genre):
    """its key, or "" when the words say nothing: "Compilation", "Various", none at all. Of "Platform / Shooter Scrolling" the
    first part counts, but role-playing wherever it stands ("Action / Tactical RPG"), and what is only "Action" gives way to
    all that says more"""
    said = plain(genre)
    if _WORDS["role"].search(said):
        return "role"
    found = [key for part in re.split(r"[/,;]", said) for key, words in _WORDS.items() if words.search(part)]
    return next((k for k in found if k != "action"), found[0] if found else "")
