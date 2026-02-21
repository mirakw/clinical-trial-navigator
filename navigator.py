"""
Clinical Trial Matching Agent
==============================
Uses Google Gemini to:
  1. Parse a patient's profile (condition, stage, age, treatments, location)
  2. Match against recruiting trials from ClinicalTrials.gov
  3. Score and rank matches based on eligibility criteria
  4. Generate actionable application guidance for each match
"""

import os
import json
from typing import Optional
from dataclasses import dataclass, field

import pandas as pd
import google.generativeai as genai

from trial_fetcher import TrialFetcher, format_trial_for_llm


@dataclass
class PatientProfile:
    """Structured representation of a patient seeking clinical trials."""
    condition: str = ""
    cancer_type: str = ""
    stage: str = ""
    age: int = 0
    sex: str = ""
    location: str = ""
    country: str = "United States"
    prior_treatments: list[str] = field(default_factory=list)
    current_medications: list[str] = field(default_factory=list)
    biomarkers: list[str] = field(default_factory=list)
    comorbidities: list[str] = field(default_factory=list)
    ecog_status: Optional[int] = None
    preferences: str = ""
    additional_notes: str = ""

    def to_text(self) -> str:
        """Convert to natural language for LLM context."""
        parts = []
        if self.condition:
            parts.append(f"Condition: {self.condition}")
        if self.cancer_type:
            parts.append(f"Cancer type: {self.cancer_type}")
        if self.stage:
            parts.append(f"Stage: {self.stage}")
        if self.age:
            parts.append(f"Age: {self.age}")
        if self.sex:
            parts.append(f"Sex: {self.sex}")
        if self.location:
            parts.append(f"Location: {self.location}, {self.country}")
        if self.prior_treatments:
            parts.append(f"Prior treatments: {', '.join(self.prior_treatments)}")
        if self.current_medications:
            parts.append(f"Current medications: {', '.join(self.current_medications)}")
        if self.biomarkers:
            parts.append(f"Biomarkers: {', '.join(self.biomarkers)}")
        if self.comorbidities:
            parts.append(f"Comorbidities: {', '.join(self.comorbidities)}")
        if self.ecog_status is not None:
            parts.append(f"ECOG Performance Status: {self.ecog_status}")
        if self.preferences:
            parts.append(f"Preferences: {self.preferences}")
        if self.additional_notes:
            parts.append(f"Notes: {self.additional_notes}")
        return "\n".join(parts)


@dataclass
class TrialMatch:
    """A scored trial match with reasoning and application guidance."""
    nct_id: str = ""
    title: str = ""
    match_score: float = 0.0
    match_reasoning: str = ""
    eligibility_assessment: str = ""
    potential_concerns: list[str] = field(default_factory=list)
    how_to_apply: str = ""
    trial_url: str = ""
    phase: str = ""
    interventions: list[str] = field(default_factory=list)
    locations_near_patient: list[str] = field(default_factory=list)
    contact_info: str = ""


def estimate_urgency(trial: dict) -> dict:
    """
    Simple heuristic urgency estimate based on trial metadata.
    Not a forecast — just common-sense flags from available dates and sizes.
    """
    urgency = {"level": "UNKNOWN", "reasons": []}

    # Completion date proximity
    completion = pd.to_datetime(trial.get("completion_date", ""), errors="coerce")
    if pd.notna(completion):
        months_left = (completion - pd.Timestamp.now()).days / 30.44
        if months_left < 6:
            urgency["reasons"].append(f"Trial completing in ~{months_left:.0f} months — apply immediately")
            urgency["level"] = "HIGH"
        elif months_left < 12:
            urgency["reasons"].append(f"Trial completing in ~{months_left:.0f} months")

    # Small enrollment target = fewer spots
    target = trial.get("enrollment_count")
    if target and target < 50:
        urgency["reasons"].append(f"Small trial ({target} participants) — limited spots")
        if urgency["level"] != "HIGH":
            urgency["level"] = "MEDIUM"
    elif target and target > 500:
        urgency["reasons"].append(f"Large trial ({target} participants) — likely has availability")

    # How long it's been recruiting
    start = pd.to_datetime(trial.get("start_date", ""), errors="coerce")
    if pd.notna(start):
        months_open = (pd.Timestamp.now() - start).days / 30.44
        if months_open > 36:
            urgency["reasons"].append(f"Recruiting for {months_open:.0f} months — may be nearing cap")
            if urgency["level"] == "UNKNOWN":
                urgency["level"] = "MEDIUM"
        elif months_open < 6:
            urgency["reasons"].append(f"Recently opened ({months_open:.0f} months ago)")

    # Single site = limited capacity
    if trial.get("location_count", 0) == 1:
        urgency["reasons"].append("Single-site trial — limited capacity")

    if urgency["level"] == "UNKNOWN":
        urgency["level"] = "NORMAL"

    return urgency


class TrialNavigator:
    """
    Main agent. Orchestrates patient intake → trial matching → application guidance.
    """

    def __init__(self, gemini_api_key: Optional[str] = None, model: str = "gemini-2.0-flash"):
        key = gemini_api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise ValueError(
                "Gemini API key required. Set GEMINI_API_KEY environment variable, "
                "or pass gemini_api_key to constructor."
            )
        genai.configure(api_key=key)
        self.model = genai.GenerativeModel(model)
        self.fetcher = TrialFetcher()

    def parse_patient_input(self, free_text: str) -> PatientProfile:
        """Parse free-text patient description into a structured profile."""
        prompt = f"""You are a clinical trial matching assistant. Parse the following patient description 
into a structured JSON profile. Extract all available information.

Patient description:
{free_text}

Return ONLY valid JSON with these fields (use empty string or empty list if unknown):
{{
    "condition": "primary condition/disease",
    "cancer_type": "specific cancer type if applicable",
    "stage": "disease stage (e.g., Stage IIIB, metastatic, early-stage)",
    "age": 0,
    "sex": "Male/Female/Other",
    "location": "city, state",
    "country": "country name",
    "prior_treatments": ["treatment1", "treatment2"],
    "current_medications": ["med1", "med2"],
    "biomarkers": ["EGFR+", "PD-L1 > 50%"],
    "comorbidities": ["condition1"],
    "ecog_status": null,
    "preferences": "any stated preferences",
    "additional_notes": "other relevant info"
}}"""

        try:
            response = self.model.generate_content(prompt)
            text = response.text.strip().replace("```json", "").replace("```", "").strip()
            data = json.loads(text)
            return PatientProfile(**{k: v for k, v in data.items()
                                     if k in PatientProfile.__dataclass_fields__})
        except Exception as e:
            print(f"  ⚠ Profile parsing error: {e}")
            return PatientProfile(condition=free_text, additional_notes=free_text)

    def find_matching_trials(
        self,
        profile: PatientProfile,
        max_trials_to_fetch: int = 100,
        top_k: int = 5,
    ) -> list[TrialMatch]:
        """
        Full matching pipeline:
          1. Fetch recruiting trials from ClinicalTrials.gov
          2. Score each trial against patient profile using Gemini
          3. Return top-K ranked matches with application guidance
        """
        search_condition = profile.cancer_type or profile.condition
        if not search_condition:
            return []

        print(f"\n  📋 Patient: {profile.cancer_type or profile.condition}, "
              f"Stage {profile.stage}, Age {profile.age}")
        print(f"  📍 Location: {profile.location}, {profile.country}")
        print(f"  🔍 Searching ClinicalTrials.gov...\n")

        trials = self.fetcher.search_recruiting_trials(
            condition=search_condition,
            location=profile.country if profile.country else None,
            max_results=max_trials_to_fetch,
        )

        if not trials:
            print("  ⚠ No recruiting trials found.")
            return []

        print(f"  ✓ Found {len(trials)} recruiting trials")
        print(f"  🤖 Scoring eligibility with Gemini...")

        # Score in batches
        scored_trials = self._score_trials_batch(profile, trials)
        scored_trials.sort(key=lambda x: x["score"], reverse=True)

        # Detailed matching for top-K
        top_candidates = scored_trials[:top_k]
        print(f"  📝 Generating match reports for top {len(top_candidates)}...")

        matches = self._generate_detailed_matches(profile, top_candidates)

        # Add urgency flags
        for match in matches:
            trial_data = next(
                (t for t in trials if t["nct_id"] == match.nct_id), None
            )
            if trial_data:
                urgency = estimate_urgency(trial_data)
                # Stash urgency info into the match reasoning
                if urgency["reasons"]:
                    match.match_reasoning += f"\n\nUrgency ({urgency['level']}): {'; '.join(urgency['reasons'])}"

        print(f"\n  ✅ Found {len(matches)} matching trials\n")
        return matches

    def _score_trials_batch(self, profile: PatientProfile, trials: list[dict]) -> list[dict]:
        """Score trials against patient profile in batches."""
        scored = []
        batch_size = 8

        for i in range(0, len(trials), batch_size):
            batch = trials[i:i + batch_size]

            trial_summaries = []
            for j, trial in enumerate(batch):
                summary = (
                    f"Trial {j+1} [{trial['nct_id']}]: {trial['brief_title']}\n"
                    f"Phase: {trial['phase']} | Enrollment: {trial.get('enrollment_count', 'N/A')}\n"
                    f"Age: {trial.get('minimum_age', 'N/A')}-{trial.get('maximum_age', 'N/A')} | Sex: {trial.get('sex', 'ALL')}\n"
                    f"Interventions: {', '.join(trial.get('intervention_names', [])[:3])}\n"
                    f"Eligibility:\n{trial.get('eligibility_criteria', 'N/A')[:800]}\n"
                )
                trial_summaries.append(summary)

            prompt = f"""You are a clinical trial eligibility expert. Score how well each trial matches this patient.

PATIENT PROFILE:
{profile.to_text()}

TRIALS TO SCORE:
{"---".join(trial_summaries)}

For each trial, return a JSON array with objects containing:
- "nct_id": the NCT ID
- "score": 0-100 eligibility match score (100 = perfect match, 0 = clearly ineligible)
- "reason": one sentence explaining the score

Consider: age range, sex, cancer type/stage match, biomarker requirements, 
prior treatment requirements, exclusion criteria, ECOG status requirements.

Return ONLY a JSON array, no other text:
[{{"nct_id": "NCT...", "score": 85, "reason": "..."}}, ...]"""

            try:
                response = self.model.generate_content(prompt)
                text = response.text.strip().replace("```json", "").replace("```", "").strip()
                batch_scores = json.loads(text)

                for score_data in batch_scores:
                    nct_id = score_data.get("nct_id", "")
                    trial_data = next((t for t in batch if t["nct_id"] == nct_id), None)
                    if trial_data:
                        scored.append({
                            "trial": trial_data,
                            "score": score_data.get("score", 0),
                            "reason": score_data.get("reason", ""),
                        })
            except Exception as e:
                for trial in batch:
                    scored.append({"trial": trial, "score": 50, "reason": f"Scoring error: {e}"})

        return scored

    def _generate_detailed_matches(
        self, profile: PatientProfile, candidates: list[dict]
    ) -> list[TrialMatch]:
        """Generate detailed match reports with application guidance."""
        matches = []

        for candidate in candidates:
            trial = candidate["trial"]

            prompt = f"""You are a patient advocate helping someone find and apply to clinical trials.

PATIENT PROFILE:
{profile.to_text()}

CLINICAL TRIAL:
{format_trial_for_llm(trial)}

Provide a detailed assessment. Return ONLY valid JSON:
{{
    "match_score": {candidate['score']},
    "match_reasoning": "2-3 sentences explaining why this trial is a good/poor match for this specific patient",
    "eligibility_assessment": "Detailed assessment of whether this patient meets the inclusion/exclusion criteria. Be specific about which criteria they meet and which might be concerns.",
    "potential_concerns": ["concern1", "concern2"],
    "how_to_apply": "Step-by-step instructions for this specific trial. Include: (1) who to contact first, (2) what information/records to have ready, (3) what the screening process typically involves, (4) any specific forms or referrals needed. Be actionable and specific."
}}"""

            try:
                response = self.model.generate_content(prompt)
                text = response.text.strip().replace("```json", "").replace("```", "").strip()
                data = json.loads(text)

                contact_parts = []
                for c in trial.get("central_contacts", []):
                    if c.get("email") or c.get("phone"):
                        contact_parts.append(
                            f"{c.get('name', 'N/A')} ({c.get('role', '')}) — "
                            f"{c.get('email', '')} {c.get('phone', '')}"
                        )

                near_locations = []
                patient_loc = (profile.location or "").lower()
                for loc in trial.get("locations", [])[:5]:
                    loc_str = f"{loc.get('facility', '')}, {loc.get('city', '')}, {loc.get('state', '')} {loc.get('country', '')}"
                    if patient_loc and (
                        patient_loc in loc.get("city", "").lower() or
                        patient_loc in loc.get("state", "").lower()
                    ):
                        near_locations.insert(0, f"⭐ {loc_str}")
                    else:
                        near_locations.append(loc_str)

                match = TrialMatch(
                    nct_id=trial["nct_id"],
                    title=trial["brief_title"],
                    match_score=data.get("match_score", candidate["score"]),
                    match_reasoning=data.get("match_reasoning", ""),
                    eligibility_assessment=data.get("eligibility_assessment", ""),
                    potential_concerns=data.get("potential_concerns", []),
                    how_to_apply=data.get("how_to_apply", ""),
                    trial_url=trial.get("url", ""),
                    phase=trial.get("phase", ""),
                    interventions=trial.get("intervention_names", [])[:5],
                    locations_near_patient=near_locations[:5],
                    contact_info="\n".join(contact_parts) if contact_parts else "See trial page for contact info",
                )
                matches.append(match)

            except Exception as e:
                matches.append(TrialMatch(
                    nct_id=trial["nct_id"],
                    title=trial["brief_title"],
                    match_score=candidate["score"],
                    match_reasoning=candidate.get("reason", f"Error: {e}"),
                    trial_url=trial.get("url", ""),
                    phase=trial.get("phase", ""),
                ))

        return matches

    def generate_report(self, profile: PatientProfile, matches: list[TrialMatch]) -> str:
        """Generate a formatted text report."""
        lines = [
            "=" * 70,
            "  CLINICAL TRIAL NAVIGATOR — MATCH REPORT",
            "=" * 70,
            "",
            f"  Patient: {profile.cancer_type or profile.condition}",
            f"  Stage: {profile.stage}  |  Age: {profile.age}  |  Sex: {profile.sex}",
            f"  Location: {profile.location}, {profile.country}",
        ]
        if profile.prior_treatments:
            lines.append(f"  Prior treatments: {', '.join(profile.prior_treatments)}")
        if profile.biomarkers:
            lines.append(f"  Biomarkers: {', '.join(profile.biomarkers)}")

        lines.extend(["", f"  Top {len(matches)} Matching Trials", "─" * 70])

        for i, match in enumerate(matches, 1):
            lines.extend([
                "",
                f"  #{i}  {match.nct_id} — Match Score: {match.match_score}/100",
                f"      {match.title}",
                f"      Phase: {match.phase}",
                f"      Interventions: {', '.join(match.interventions[:3])}",
                "",
                f"      WHY THIS MATCHES:",
                f"      {match.match_reasoning}",
                "",
                f"      ELIGIBILITY ASSESSMENT:",
                f"      {match.eligibility_assessment}",
            ])
            if match.potential_concerns:
                lines.append(f"      ⚠ CONCERNS: {'; '.join(match.potential_concerns)}")
            lines.extend([
                "",
                f"      HOW TO APPLY:",
                f"      {match.how_to_apply}",
                "",
                f"      CONTACT: {match.contact_info}",
                f"      URL: {match.trial_url}",
                "",
                "─" * 70,
            ])

        lines.extend([
            "",
            "  ⚕ DISCLAIMER: This report is for informational purposes only.",
            "    Always consult your oncologist before enrolling in a clinical trial.",
            "",
        ])

        return "\n".join(lines)

    def run(self, patient_description: str, top_k: int = 5) -> tuple[PatientProfile, list[TrialMatch], str]:
        """
        Full pipeline: parse → match → report.

        Returns: (profile, matches, report_text)
        """
        print("\n  🏥 Clinical Trial Navigator")
        print("  " + "=" * 40)

        print("\n  Step 1: Understanding patient profile...")
        profile = self.parse_patient_input(patient_description)
        print(f"  ✓ Parsed: {profile.cancer_type or profile.condition}")

        print("\n  Step 2: Finding matching trials...")
        matches = self.find_matching_trials(profile, top_k=top_k)

        report = self.generate_report(profile, matches)
        return profile, matches, report
