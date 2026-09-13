"""Conservative browser classification, not a replacement for engine validation.

Coverage rules follow idMaterial::Parse in id Software's Doom 3 Material.cpp.
Unsupported/custom programs stay unclassified rather than suggesting safe sealing.
"""
import re

CATEGORIES = ("Opaque", "Perforated", "Translucent", "Other / Unclassified")


def classify_coverage(definition):
    clean = re.sub(r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\r\n]*', lambda m: m.group() if m.group().startswith('"') else ' ', definition, flags=re.S)
    render_dependent = bool(re.search(r'\b(?:map|fragmentmap)\s+(?:\d+\s+)?"?_currentrender\b', clean, re.I))
    clean = re.sub(r'"(?:\\.|[^"\\])*"', '__quoted__', clean)
    tokens = re.findall(r'[{}]|[^\s{},]+', clean.lower())
    if not tokens or tokens.count('{') != tokens.count('}'):
        return CATEGORIES[3], "Missing or malformed declaration; sealing unknown."
    depth = 0
    explicit = None
    interaction = False
    stages = []
    current = None
    for token in tokens:
        if token == '{':
            depth += 1
            if depth == 2:
                current = []
                stages.append(current)
        elif token == '}':
            depth -= 1
            if depth < 0:
                return CATEGORIES[3], "Malformed declaration; sealing unknown."
        elif depth == 1:
            if token in ('forceopaque', 'mirror'):
                explicit = CATEGORIES[0]
            elif token == 'translucent':
                explicit = CATEGORIES[2]
            elif token in ('diffusemap', 'bumpmap', 'specularmap'):
                interaction = True
        elif depth == 2:
            current.append(token)
            if token == 'alphatest':
                explicit = CATEGORIES[1]
    if render_dependent or any(token in tokens for token in ('program', 'fragmentprogram', 'vertexprogram', '_currentrender')):
        return CATEGORIES[3], "Custom/render-dependent stage; confirm coverage in Doom 3."
    if explicit:
        return explicit, "Explicit material coverage (declaration order respected)."
    for stage in stages:
        for i, token in enumerate(stage[:-1]):
            if token == 'blend' and stage[i+1] in ('diffusemap', 'bumpmap', 'specularmap'):
                interaction = True
    if interaction:
        return CATEGORIES[0], "Interaction stage without explicit transparency."
    if not stages:
        return CATEGORIES[3], "No rendering stage; editor image alone does not prove opacity."
    first = stages[0]
    if 'blend' not in first:
        return CATEGORIES[0], "Unblended ambient stage."
    i = first.index('blend')
    blend = first[i+1:i+3]
    if blend and blend[0] in ('add', 'blend', 'filter', 'modulate'):
        return CATEGORIES[2], "Ambient stage blends with the destination."
    if len(blend) == 2 and all(value.startswith('gl_') for value in blend):
        source, destination = blend
        dependent = source in ('gl_dst_color', 'gl_one_minus_dst_color', 'gl_dst_alpha', 'gl_one_minus_dst_alpha')
        category = CATEGORIES[2] if destination != 'gl_zero' or dependent else CATEGORIES[0]
        return category, "Explicit ambient blend factors."
    return CATEGORIES[3], "Unsupported blend; sealing unknown."


def coverage_hint(category):
    if category in CATEGORIES[1:3]:
        return "Does not seal the map. Use an opaque structural enclosure behind it."
    if category == CATEGORIES[0]:
        return "Opaque coverage; this does not validate enclosure geometry."
    return "Do not assume this material seals the map; verify with dmap."
