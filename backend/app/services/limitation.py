from datetime import date, datetime
from app.schemas import Limitation

# EDIT HERE: Statutory / filing benchmark limits (in days) by case category
LIMITATION_RULES: dict[str, tuple[int, str]] = {
    "cheque": (1095, "Criminal complaint under 489-F PPC has no strict bar (prompt filing advised); civil recovery under Order XXXVII CPC has a 3-year (1,095-day) limit."),
    "contract": (1095, "Civil suit for breach of contract / recovery generally carries a 3-year (1,095-day) limitation period."),
    "theft": (1095, "Criminal offences under 379/382 PPC should be reported promptly; unexplained delay weakens credibility."),
    "firing": (1095, "Serious cognizable offences under 324 PPC require prompt FIR & MLC; delay requires strong explanation."),
    "cyber": (1095, "Cybercrime complaints under PECA 2016 should be lodged promptly with FIA while preserving digital/IP logs."),
    "property": (4380, "Property/injunction claims vary (typically 6 months under Sec 9 Specific Relief Act for dispossession, up to 6–12 years for declaration/possession)."),
    "family": (1095, "Family claims (khula, maintenance, dower) are governed by the Family Courts Act; prompt filing preserves arrears."),
    "default": (1095, "General civil limitation benchmark is 3 years (1,095 days); prompt action is advised."),
}


def _pick_rule(case_type: str) -> tuple[int, str]:
    low = (case_type or "").lower()
    if any(w in low for w in ("cheque", "489", "dishonour", "bounce")):
        return LIMITATION_RULES["cheque"]
    if any(w in low for w in ("theft", "snatch", "mobile", "379", "382")):
        return LIMITATION_RULES["theft"]
    if any(w in low for w in ("firing", "murder", "324", "assault", "hurt")):
        return LIMITATION_RULES["firing"]
    if any(w in low for w in ("cyber", "peca", "hack", "whatsapp", "fia", "data")):
        return LIMITATION_RULES["cyber"]
    if any(w in low for w in ("property", "land", "stay", "injunction", "tenant", "eviction", "rent")):
        return LIMITATION_RULES["property"]
    if any(w in low for w in ("khula", "divorce", "family", "maintenance", "custody")):
        return LIMITATION_RULES["family"]
    if any(w in low for w in ("contract", "breach", "recovery", "agreement")):
        return LIMITATION_RULES["contract"]
    return LIMITATION_RULES["default"]


def check_limitation(incident_date: str | None, case_type: str, today: date | None = None) -> Limitation:
    """Compute days passed since incident_date and return limitation status in plain Python."""
    raw = (incident_date or "").strip()
    if not raw:
        return Limitation(
            days_passed=None,
            status="unknown",
            note="No incident date provided; verify limitation period manually.",
        )

    parsed: date | None = None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(raw[:10], fmt).date()
            break
        except ValueError:
            continue

    if parsed is None:
        return Limitation(
            days_passed=None,
            status="unknown",
            note=f"Could not parse incident date '{raw}'. Use YYYY-MM-DD.",
        )

    ref_today = today or date.today()
    days_passed = (ref_today - parsed).days
    if days_passed < 0:
        return Limitation(
            days_passed=0,
            status="within_limit",
            note="Incident date is in the future or today; please double-check the date.",
        )

    max_days, rule_note = _pick_rule(case_type)
    if days_passed > max_days:
        status = "expired"
        note = f"{days_passed} days passed (exceeds {max_days}-day benchmark). {rule_note}"
    elif days_passed > 365:
        status = "near_limit"
        note = f"{days_passed} days passed (over 1 year old). {rule_note}"
    else:
        status = "within_limit"
        note = f"{days_passed} days passed (well within time). {rule_note}"

    return Limitation(days_passed=days_passed, status=status, note=note)
