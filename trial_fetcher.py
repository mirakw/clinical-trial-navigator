"""
ClinicalTrials.gov API v2 Client
==================================
Fetches recruiting clinical trials and parses eligibility criteria,
enrollment data, contact info, and site locations.

API: https://clinicaltrials.gov/data-api/api
No auth required. Rate limit: ~10 req/sec.
"""

import requests
import time
from datetime import datetime
from typing import Optional


class TrialFetcher:
    """Fetch and parse clinical trials from ClinicalTrials.gov API v2."""

    BASE_URL = "https://clinicaltrials.gov/api/v2/studies"

    def __init__(self, delay: float = 0.12):
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "ClinicalTrialNavigator/1.0"
        })

    def search_recruiting_trials(
        self,
        condition: str,
        location: Optional[str] = None,
        max_results: int = 200,
        phase: Optional[str] = None,
    ) -> list[dict]:
        """
        Search for actively recruiting trials for a condition.

        Args:
            condition: Disease/condition (e.g., "breast cancer", "non-small cell lung cancer")
            location: Optional location filter (e.g., "United States", "California")
            max_results: Max studies to return
            phase: Optional phase filter ("PHASE1", "PHASE2", "PHASE3")

        Returns:
            List of parsed trial dictionaries with eligibility, enrollment, contacts
        """
        all_studies = []
        page_token = None
        page_size = min(max_results, 100)

        while len(all_studies) < max_results:
            params = {
                "query.cond": condition,
                "filter.overallStatus": "RECRUITING",
                "pageSize": page_size,
                "format": "json",
                "countTotal": "true",
            }

            if phase:
                params["filter.phase"] = phase
            if location:
                params["query.locn"] = location
            if page_token:
                params["pageToken"] = page_token

            try:
                resp = self.session.get(self.BASE_URL, params=params, timeout=30)
                resp.raise_for_status()
                data = resp.json()
            except requests.RequestException as e:
                print(f"  ⚠ API error: {e}")
                break

            studies = data.get("studies", [])
            if not studies:
                break

            for study in studies:
                parsed = self._parse_study(study)
                if parsed:
                    all_studies.append(parsed)

            page_token = data.get("nextPageToken")
            if not page_token:
                break

            time.sleep(self.delay)

        return all_studies[:max_results]

    def get_study(self, nct_id: str) -> Optional[dict]:
        """Fetch a single study by NCT ID."""
        try:
            resp = self.session.get(
                f"{self.BASE_URL}/{nct_id}",
                params={"format": "json"},
                timeout=30
            )
            resp.raise_for_status()
            return self._parse_study(resp.json())
        except requests.RequestException:
            return None

    def _parse_study(self, raw: dict) -> Optional[dict]:
        """Parse nested API response into a flat, usable dictionary."""
        try:
            proto = raw.get("protocolSection", {})
            id_mod = proto.get("identificationModule", {})
            status_mod = proto.get("statusModule", {})
            design_mod = proto.get("designModule", {})
            elig_mod = proto.get("eligibilityModule", {})
            sponsor_mod = proto.get("sponsorCollaboratorsModule", {})
            cond_mod = proto.get("conditionsModule", {})
            arms_mod = proto.get("armsInterventionsModule", {})
            contacts_mod = proto.get("contactsLocationsModule", {})
            desc_mod = proto.get("descriptionModule", {})
            outcomes_mod = proto.get("outcomesModule", {})

            enrollment_info = design_mod.get("enrollmentInfo", {})
            lead_sponsor = sponsor_mod.get("leadSponsor", {})
            phases = design_mod.get("phases", [])
            start_struct = status_mod.get("startDateStruct", {})
            completion_struct = status_mod.get("completionDateStruct", {})
            primary_completion_struct = status_mod.get("primaryCompletionDateStruct", {})
            interventions = arms_mod.get("interventions", [])
            locations = contacts_mod.get("locations", [])
            central_contacts = contacts_mod.get("centralContacts", [])
            primary_outcomes = outcomes_mod.get("primaryOutcomes", [])
            design_info = design_mod.get("designInfo", {})

            # Parse locations
            parsed_locations = []
            for loc in locations[:20]:
                parsed_loc = {
                    "facility": loc.get("facility", ""),
                    "city": loc.get("city", ""),
                    "state": loc.get("state", ""),
                    "country": loc.get("country", ""),
                    "zip": loc.get("zip", ""),
                    "status": loc.get("status", ""),
                }
                site_contacts = loc.get("contacts", [])
                if site_contacts:
                    parsed_loc["contact_name"] = site_contacts[0].get("name", "")
                    parsed_loc["contact_phone"] = site_contacts[0].get("phone", "")
                    parsed_loc["contact_email"] = site_contacts[0].get("email", "")
                parsed_locations.append(parsed_loc)

            # Parse central contacts
            parsed_contacts = []
            for c in central_contacts:
                parsed_contacts.append({
                    "name": c.get("name", ""),
                    "role": c.get("role", ""),
                    "phone": c.get("phone", ""),
                    "email": c.get("email", ""),
                })

            countries = list(set(
                loc.get("country", "") for loc in locations if loc.get("country")
            ))

            return {
                "nct_id": id_mod.get("nctId", ""),
                "brief_title": id_mod.get("briefTitle", ""),
                "official_title": id_mod.get("officialTitle", ""),
                "overall_status": status_mod.get("overallStatus", ""),
                "phase": ", ".join(phases) if phases else "N/A",
                "study_type": design_mod.get("studyType", ""),
                "enrollment_count": enrollment_info.get("count"),
                "enrollment_type": enrollment_info.get("type", ""),
                "start_date": start_struct.get("date", ""),
                "completion_date": completion_struct.get("date", ""),
                "primary_completion_date": primary_completion_struct.get("date", ""),
                "study_first_post_date": status_mod.get(
                    "studyFirstPostDateStruct", {}
                ).get("date", ""),
                "lead_sponsor": lead_sponsor.get("name", ""),
                "sponsor_class": lead_sponsor.get("class", ""),
                "conditions": cond_mod.get("conditions", []),
                "keywords": cond_mod.get("keywords", []),
                "intervention_types": list(set(
                    i.get("type", "") for i in interventions
                )),
                "intervention_names": [i.get("name", "") for i in interventions],
                "intervention_descriptions": [
                    i.get("description", "") for i in interventions
                ],
                "eligibility_criteria": elig_mod.get("eligibilityCriteria", ""),
                "sex": elig_mod.get("sex", "ALL"),
                "minimum_age": elig_mod.get("minimumAge", ""),
                "maximum_age": elig_mod.get("maximumAge", ""),
                "healthy_volunteers": elig_mod.get("healthyVolunteers", False),
                "brief_summary": desc_mod.get("briefSummary", ""),
                "detailed_description": desc_mod.get("detailedDescription", ""),
                "allocation": design_info.get("allocation", ""),
                "intervention_model": design_info.get("interventionModel", ""),
                "primary_purpose": design_info.get("primaryPurpose", ""),
                "masking": design_info.get("maskingInfo", {}).get("masking", ""),
                "primary_outcomes": [
                    {"measure": o.get("measure", ""), "timeframe": o.get("timeFrame", "")}
                    for o in primary_outcomes[:5]
                ],
                "central_contacts": parsed_contacts,
                "locations": parsed_locations,
                "location_count": len(locations),
                "countries": countries,
                "url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId', '')}",
            }

        except Exception:
            return None


def format_trial_for_llm(trial: dict) -> str:
    """Format a trial into a concise text block for LLM context."""
    parts = [
        f"## {trial['nct_id']}: {trial['brief_title']}",
        f"Phase: {trial['phase']} | Status: {trial['overall_status']}",
        f"Sponsor: {trial['lead_sponsor']} ({trial['sponsor_class']})",
        f"Enrollment target: {trial.get('enrollment_count', 'N/A')}",
        f"Start: {trial['start_date']} | Est. completion: {trial['completion_date']}",
    ]

    if trial.get("intervention_names"):
        parts.append(f"Interventions: {', '.join(trial['intervention_names'][:5])}")

    if trial.get("brief_summary"):
        parts.append(f"Summary: {trial['brief_summary'][:500]}")

    parts.append(f"Age: {trial.get('minimum_age', 'N/A')} - {trial.get('maximum_age', 'N/A')}")
    parts.append(f"Sex: {trial.get('sex', 'ALL')}")

    if trial.get("eligibility_criteria"):
        parts.append(f"Eligibility Criteria:\n{trial['eligibility_criteria'][:2000]}")

    if trial.get("locations"):
        loc_strs = []
        for loc in trial["locations"][:5]:
            loc_str = f"  - {loc.get('facility', 'N/A')}, {loc.get('city', '')}, {loc.get('state', '')} {loc.get('country', '')}"
            if loc.get("contact_email"):
                loc_str += f" (Contact: {loc['contact_email']})"
            loc_strs.append(loc_str)
        parts.append("Locations:\n" + "\n".join(loc_strs))

    if trial.get("central_contacts"):
        for c in trial["central_contacts"][:2]:
            parts.append(
                f"Contact: {c.get('name', '')} ({c.get('role', '')}) "
                f"- {c.get('email', '')} {c.get('phone', '')}"
            )

    parts.append(f"URL: {trial['url']}")
    return "\n".join(parts)
