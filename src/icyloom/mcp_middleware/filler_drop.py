"""Suppression du filler (mots de remplissage, hédges, articles) - 8 passes imbriquées.

Basé sur caveman-shrink/compress.js : fillerDrop avec 8 patterns de nettoyage.
"""

import re
from typing import Callable

# Pass 1: Hédges et atténuations (anglais + français)
HEDGE_PATTERNS = [
    r"\b(I think|I believe|I feel|It seems|It appears|It looks like|It sounds like)\b",
    r"\b(je pense|je crois|il me semble|il paraît|à mon avis|selon moi)\b",
    r"\b(probably|likely|maybe|perhaps|possibly|potentially)\b",
    r"\b(probablement|sans doute|peut-être|éventuellement|possiblement)\b",
    r"\b(sort of|kind of|type of|more or less|roughly|approximately)\b",
    r"\b(à peu près|à peu près|à peu près|grosso modo|approximativement)\b",
]

# Pass 2: Filler words (anglais + français)
FILLER_WORDS = [
    r"\b(basically|essentially|actually|literally|simply|just|really|very|quite|rather)\b",
    r"\b(en fait|en réalité|simplement|juste|vraiment|très|assez|plutôt)\b",
    r"\b(obviously|clearly|naturally|of course|certainly|surely)\b",
    r"\b(évidemment|clairement|naturellement|bien sûr|certainement|sûrement)\b",
]

# Pass 3: Transitions faibles
WEAK_TRANSITIONS = [
    r"\b(so|well|now|then|anyway|anyhow|by the way|incidentally)\b",
    r"\b(alors|donc|maintenant|ensuite|bref|d'ailleurs|au fait)\b",
    r"\b(however|nevertheless|nonetheless|moreover|furthermore)\b",
    r"\b(cependant|néanmoins|par ailleurs|de plus|en outre)\b",
]

# Pass 4: Phrases d'introduction inutiles
INTRO_PHRASES = [
    r"^(Here is|Here are|This is|These are|The following|Below is|Below are)\b",
    r"^(Voici|Voilà|Ci-dessous|Ce qui suit|Les éléments suivants)\b",
    r"^(I will|I'll|Let me|Allow me to)\s+(show|explain|demonstrate|provide|give)\b",
    r"^(Je vais|Permettez-moi de)\s+(vous montrer|expliquer|démontrer|fournir|donner)\b",
]

# Pass 5: Conclusions redondantes
REDUNDANT_CONCLUSIONS = [
    r"\b(In conclusion|To summarize|In summary|Overall|All in all|Finally)\b",
    r"\b(En conclusion|Pour résumer|En résumé|Globalement|Au final|Finalement)\b",
    r"\b(That's it|That's all|Nothing more|End of)\b",
    r"\b(C'est tout|Rien de plus|Fin)\b",
]

# Pass 6: Articles et déterminants en début de phrase (si isolés)
LEADING_ARTICLES = [
    r"^(The|A|An)\s+",
    r"^(Le|La|Les|Un|Une|Des)\s+",
]

# Pass 7: Ponctuation redondante
REDUNDANT_PUNCT = [
    r"\.{3,}",  # ... ou plus
    r"[!?]{2,}",  # !! ?? !? etc
    r"\s+([.,;:])",  # espace avant ponctuation
    r"([.,;:])\s{2,}",  # double espace après ponctuation
]

# Pass 8: Espaces multiples et lignes vides excessives
WHITESPACE_CLEANUP = [
    r"[ \t]{2,}",  # espaces/tabs multiples
    r"\n{3,}",  # 3+ sauts de ligne
    r"^\s+|\s+$",  # espaces début/fin
]

# Tous les patterns combinés par passe
FILLER_PATTERNS: list[list[re.Pattern]] = [
    [re.compile(p, re.IGNORECASE) for p in HEDGE_PATTERNS],
    [re.compile(p, re.IGNORECASE) for p in FILLER_WORDS],
    [re.compile(p, re.IGNORECASE) for p in WEAK_TRANSITIONS],
    [re.compile(p, re.IGNORECASE) for p in INTRO_PHRASES],
    [re.compile(p, re.IGNORECASE) for p in REDUNDANT_CONCLUSIONS],
    [re.compile(p, re.IGNORECASE) for p in LEADING_ARTICLES],
    [re.compile(p) for p in REDUNDANT_PUNCT],
    [re.compile(p) for p in WHITESPACE_CLEANUP],
]


def drop_filler(text: str, passes: int = 8) -> str:
    """Applique les passes de suppression de filler.
    
    Args:
        text: Texte à nettoyer
        passes: Nombre de passes à appliquer (1-8, défaut 8)
    
    Returns:
        Texte nettoyé.
    """
    if not text:
        return text
    
    result = text
    for i in range(min(passes, len(FILLER_PATTERNS))):
        for pattern in FILLER_PATTERNS[i]:
            result = pattern.sub(" " if i < 6 else "", result)
        # Nettoyer espaces après chaque passe
        result = re.sub(r"[ \t]{2,}", " ", result)
        result = re.sub(r"\n{3,}", "\n\n", result)
    
    return result.strip()


def drop_filler_preserving(text: str, protected_segments: list[tuple[int, int, str]], 
                           passes: int = 8) -> str:
    """Supprime le filler en préservant des segments protégés.
    
    Args:
        text: Texte original
        protected_segments: Liste de (start, end, matched) à protéger
        passes: Nombre de passes
    
    Returns:
        Texte nettoyé avec segments protégés intacts.
    """
    if not text:
        return text
    
    if not protected_segments:
        return drop_filler(text, passes)
    
    # Reconstruire en appliquant drop_filler seulement aux parties non-protégées
    # Préserver l'espacement original autour des segments protégés
    parts: list[str] = []
    last_end = 0
    
    for start, end, matched in protected_segments:
        if start > last_end:
            before = text[last_end:start]
            processed = drop_filler(before, passes)
            parts.append(processed)
        parts.append(matched)
        last_end = end
    
    if last_end < len(text):
        after = text[last_end:]
        processed = drop_filler(after, passes)
        parts.append(processed)
    
    # Join - the parts already contain their original whitespace
    # But protected segments don't include surrounding whitespace
    # So we need to ensure spaces between parts
    result_parts = []
    for i, part in enumerate(parts):
        if i > 0:
            prev = parts[i-1]
            # Add space if neither ends with space nor starts with space
            if prev and not prev[-1].isspace() and part and not part[0].isspace():
                result_parts.append(" ")
        result_parts.append(part)
    
    result = "".join(result_parts)
    # Normalize whitespace
    result = re.sub(r"[ \t]{2,}", " ", result)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def shorten_smart(text: str, limit: int, protected_segments: list[tuple[int, int, str]] | None = None) -> str:
    """Raccourcit intelligemment à une frontière de phrase/mot, en protégeant segments.
    
    Args:
        text: Texte à raccourcir
        limit: Longueur maximale
        protected_segments: Segments à ne pas couper (optionnel)
    
    Returns:
        Texte raccourci.
    """
    if not text or len(text) <= limit:
        return text
    
    if not protected_segments:
        return _truncate_at_boundary(text, limit)
    
    # Identifier les segments non-protégés (avant, entre, après)
    non_protected_spans: list[tuple[int, int]] = []
    last_end = 0
    for start, end, _ in protected_segments:
        if start > last_end:
            non_protected_spans.append((last_end, start))
        last_end = end
    if last_end < len(text):
        non_protected_spans.append((last_end, len(text)))
    
    if not non_protected_spans:
        # Tout est protégé - retourner tel quel (tronqué si nécessaire sans couper protégé)
        protected_text = "".join(matched for _, _, matched in protected_segments)
        return protected_text[:limit]
    
    # Budget total pour parties non-protégées
    protected_chars = sum(end - start for start, end, _ in protected_segments)
    total_non_protected_chars = sum(end - start for start, end in non_protected_spans)
    available_budget = max(10, limit - protected_chars - 2)  # marge
    
    # Si tout tient, pas de troncature nécessaire
    if protected_chars + total_non_protected_chars <= limit:
        return text
    
    # Distribuer le budget proportionnellement
    parts: list[str] = []
    np_idx = 0
    last_end = 0
    
    def add_part(part: str):
        """Ajoute une partie avec gestion d'espacement."""
        if not part:
            return
        if parts:
            prev = parts[-1]
            if prev and not prev[-1].isspace() and not part[0].isspace():
                parts.append(" ")
        parts.append(part)
    
    for start, end, matched in protected_segments:
        # Partie non-protégée avant ce segment protégé
        if start > last_end:
            span_start, span_end = non_protected_spans[np_idx]
            np_idx += 1
            before_text = text[span_start:span_end]
            portion_budget = max(5, int(available_budget * (span_end - span_start) / total_non_protected_chars))
            truncated = _truncate_at_boundary(before_text, portion_budget)
            add_part(truncated)
        add_part(matched)
        last_end = end
    
    # Partie non-protégée après le dernier segment
    if last_end < len(text) and np_idx < len(non_protected_spans):
        span_start, span_end = non_protected_spans[np_idx]
        after_text = text[span_start:span_end]
        portion_budget = max(5, int(available_budget * (span_end - span_start) / total_non_protected_chars))
        truncated = _truncate_at_boundary(after_text, portion_budget)
        add_part(truncated)
    
    result = "".join(parts)
    # Sécurité: si encore trop long, tronquer mais éviter de couper au milieu d'un segment protégé
    if len(result) > limit:
        cut = result[:limit]
        last_space = cut.rfind(" ")
        if last_space > limit * 0.5:
            return cut[:last_space].rstrip() + "…"
        return cut.rstrip() + "…"
    
    return result


def _truncate_at_boundary(text: str, limit: int) -> str:
    """Tronque à une frontière de phrase ou de mot."""
    text = text.strip()
    if len(text) <= limit:
        return text
    
    cut = text[:limit]
    
    # Chercher frontière de phrase
    for sep in (". ", "? ", "! ", "; ", ", "):
        pos = cut.rfind(sep)
        if pos > limit * 0.5:
            return cut[:pos].rstrip() + "…"
    
    # Frontière de mot
    pos = cut.rfind(" ")
    if pos > limit * 0.5:
        return cut[:pos].rstrip() + "…"
    
    return cut.rstrip() + "…"