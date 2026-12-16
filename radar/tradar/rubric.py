"""Fit score 0-3 from a RUBRIC, not a gut feeling.
Gemini only classifies each tender into two CLOSED vocabularies (theme, activity). Python then computes the score from a fixed table.
Same two labels always give the same score; the table is the single place to change what 'fit' means.

  3 = a theme CHES has delivered, done through an activity CHES does   (e.g. health camp + camp, school health + screening, de-addiction + awareness)
  2 = CHES theme with a different activity (study, event management, running a facility, printing)  OR  adjacent theme through a CHES activity (sanitation IEC, child-marriage awareness)
  1 = adjacent theme with a different activity, or skilling/livelihood
  0 = not a social-sector topic (construction, IT, industrial, finance, defence ...)
"""

THEMES = {
    "school_health": "health check-ups, screening, hygiene in schools",
    "community_health_camp": "medical or health camps and screening camps (eye, dental, cancer, general)",
    "hiv_aids": "HIV/AIDS, STI, TB-HIV prevention, care and support",
    "de_addiction_tobacco": "drug or alcohol de-addiction, tobacco control, Nasha Mukt",
    "first_aid_fire_safety": "first aid, CPR, fire safety, disaster-preparedness training",
    "maternal_child_health": "RCH, antenatal and postnatal care, immunisation, newborn and child health",
    "adolescent_health": "adolescent health, life skills, menstrual hygiene",
    "senior_citizen_care": "elderly care and old-age services",
    "yoga_wellness": "yoga, meditation, wellness",
    "women_health": "women's health, reproductive health",
    "mental_health": "counselling, mental wellbeing",
    "nutrition": "nutrition awareness, anaemia, malnutrition programmes (NOT food or ration supply)",
    "general_health_awareness": "any other public-health awareness (non-communicable disease, seasonal disease, hygiene)",
    "sanitation_swachh": "Swachh Bharat behaviour change, waste-management awareness and training (NOT cleaning or housekeeping contracts, NOT engineering or technical reports on waste plants)",
    "child_protection_rights": "child marriage, trafficking, child labour, POCSO, child rights",
    "gender_empowerment": "women empowerment, self-help groups, gender equality",
    "education_literacy": "schooling, adult education, literacy",
    "skilling_livelihood": "vocational skilling, livelihood, jobs, placement",
    "disability": "services for persons with disabilities",
    "environment_awareness": "environment, water, climate awareness",
    "civic_awareness_other": "other civic or social awareness (road safety, cyber safety, voter awareness)",
    "non_social": "NOT a social-sector topic: construction, IT, industrial, finance, defence, transport, legal, audit, cleaning or housekeeping or maintenance contracts, engineering or technical studies, catering, branding of a company",
}
ACTIVITIES = {
    "camp_screening": "health camp or screening camp",
    "awareness_campaign_iec": "awareness or IEC campaign: posters, wall writing, media, material-based communication",
    "street_play_events": "street plays, nukkad natak, rallies, melas, community events run as a programme",
    "training_workshop": "training, workshop, capacity building, sensitisation sessions",
    "counselling_outreach": "counselling, home visits, community outreach, care and support",
    "ngo_selection_or_empanelment": "selecting or empanelling NGOs or implementing partners",
    "study_survey_evaluation": "survey, baseline, evaluation, research, consultancy study",
    "event_management": "commercial event, seminar or exhibition management",
    "facility_operation": "running or maintaining a centre, shelter, crèche, hospital service or facility",
    "material_supply_printing": "printing or supplying material or kits",
    "other": "none of the above",
}
CORE_THEMES = {"school_health", "community_health_camp", "hiv_aids", "de_addiction_tobacco", "first_aid_fire_safety", "maternal_child_health", "adolescent_health",
               "senior_citizen_care", "yoga_wellness", "women_health", "mental_health", "nutrition", "general_health_awareness"}
ADJ_THEMES = {"sanitation_swachh", "child_protection_rights", "gender_empowerment", "education_literacy", "disability", "environment_awareness", "civic_awareness_other"}
VOICE_ACTS = {"awareness_campaign_iec", "street_play_events", "counselling_outreach", "ngo_selection_or_empanelment"}
CORE_ACTS = {"camp_screening", "awareness_campaign_iec", "street_play_events", "training_workshop", "counselling_outreach", "ngo_selection_or_empanelment"}


def fit(theme, activity):
    """Deterministic 0-3. Unknown labels are rejected by the caller before this is used."""
    if theme == "non_social":
        # 12 Nov audit: Gemini's theme call flips on odd cards. If the work itself is something NGOs do (awareness, street play, counselling, NGO selection), keep it as 1 so a human sees it.
        return 1 if activity in VOICE_ACTS else 0
    core_a = activity in CORE_ACTS
    if theme in CORE_THEMES:
        return 3 if core_a else 2
    if theme in ADJ_THEMES:
        return 2 if core_a else 1
    return 1                                    # skilling_livelihood and anything else social


def vocab_text():
    t = "THEME (pick exactly one):\n" + "\n".join(f" {k}: {v}" for k, v in THEMES.items())
    a = "ACTIVITY (pick exactly one, the main thing the buyer wants done):\n" + "\n".join(f" {k}: {v}" for k, v in ACTIVITIES.items())
    return t + "\n" + a
