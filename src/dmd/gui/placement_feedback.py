"""Inline recovery with original diagnostics in the existing Output panel."""
MESSAGES = {
    "WALL_REQUIRES_ORTHOGONAL_RECTANGULAR_COMPONENT": "Pick a rectangular wall aligned with X or Y. Angled pieces cannot use this tool.",
    "OPENINGS_BLOCKED": "This would block an opening. Move the piece away from the passage.",
    "RESERVATIONS_BLOCKED": "This area is reserved. Choose another position.",
    "STRUCTURAL_OPENING_UNRESOLVED": "The opening is not built yet. Finish it before placing this piece.",
    "OFF_GRID": "The edges miss the active grid. Adjust the dimensions or choose a finer grid.",
    "OUTSIDE_SCOPE": "The piece extends outside this space. Move it inward or reduce its size.",
    "OUTSIDE_DECK_ENVELOPE": "The piece exceeds the Deck bounds. Check its level and height.",
    "PHYSICAL_COLLISION": "Another solid occupies this space. Move or shorten the piece.",
    "CLEARANCE_COLLISION": "The piece touches occupied space. Move it to a clear area.",
    "INSUFFICIENT_CLEARANCE": "There is too little space around this piece. Move it away from nearby solids.",
    "STRUCTURAL_PLACEMENT": "Cannot confirm support. Choose a continuous face or shorten the piece.",
}


def details(window, text):
    if getattr(window, '_last_placement_detail', None) != text:
        window.output_panel.write(text)
        window._last_placement_detail = text


def preview_error(window, assessment):
    issues = [d for d in assessment.diagnostics if d.severity != 'INFO']
    details(window, '\n'.join(dict.fromkeys(
        f"{d.severity} {d.code} {d.source_ids} {d.message}" for d in issues
    )) or assessment.state.value)
    if assessment.state.value == 'STALE':
        return ValueError("The project changed. Preview again before accepting.")
    codes = {d.code for d in issues if d.severity == 'ERROR'}
    return ValueError(next((msg for code, msg in MESSAGES.items() if code in codes),
                           "Preview could not be verified. Check the selection and dimensions. See Output."))
