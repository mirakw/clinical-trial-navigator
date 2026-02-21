# 🏥 Clinical Trial Navigator

**An AI agent that matches cancer patients to clinical trials and provides step-by-step application guidance.**

> *My family is navigating clinical trials right now. I've seen how slow, confusing, and fragmented the process is — from finding the right trial, to understanding eligibility, to figuring out how to actually apply. This project exists because I believe AI can make that experience better.*

---

## What It Does

You describe a patient's situation in plain language. The agent:

1. **Parses** the description into a structured profile (condition, stage, biomarkers, prior treatments, location)
2. **Searches** ClinicalTrials.gov for actively recruiting trials
3. **Scores** each trial's eligibility criteria against the patient using Gemini AI
4. **Ranks** the best matches and flags potential concerns
5. **Generates** step-by-step application instructions — who to contact, what records to bring, what screening involves

### Example

```
Input: "52 year old female with HER2+ metastatic breast cancer, Stage IV.
        Previously treated with trastuzumab + docetaxel. BRCA2 mutation.
        Located in San Francisco. Interested in immunotherapy."

Output:
  #1  NCT05XXX — Match Score: 92/100
      Phase III — Trastuzumab deruxtecan + pembrolizumab

      WHY: HER2+ metastatic breast cancer after prior trastuzumab —
      this trial targets second-line HER2+ patients with ADC + immunotherapy.

      HOW TO APPLY:
      1. Contact Dr. [Name] at UCSF: [email]
      2. Bring recent HER2 IHC/FISH results, BRCA report, CT scans
      3. Screening involves blood work, cardiac echo, tumor biopsy...
```

---

## Quick Start

```bash
git clone https://github.com/YOUR_USERNAME/clinical-trial-navigator.git
cd clinical-trial-navigator

pip install -r requirements.txt

export GEMINI_API_KEY="your-key-here"  # Free at https://aistudio.google.com/apikey

# Interactive mode — describe a patient's situation
python main.py

# Direct query
python main.py --query "58yo male, stage IIIB NSCLC, EGFR+, failed erlotinib, in NYC"

# Run demo with 3 preset cancer scenarios
python main.py --demo
```

### Notebook

```bash
pip install jupyter
jupyter notebook demo_notebook.ipynb
```

---

## Architecture

```
Patient Description (free text)
    │
    ▼
Gemini (structured extraction) → PatientProfile
    │
    ▼
ClinicalTrials.gov API v2 → Fetch recruiting trials
    │
    ▼
Gemini (batch scoring) → Score eligibility criteria per trial
    │
    ▼
Gemini (guidance generation) → Step-by-step application instructions
    │
    ▼
Match Report (ranked trials + contacts + how to apply)
```

---

## How Matching Works

The agent reads each trial's **inclusion/exclusion criteria** (often 2-3 pages of dense clinical text) and evaluates the patient against them:

- Age and sex requirements
- Cancer type and staging match
- Required/excluded biomarkers (HER2, EGFR, PD-L1, BRCA, MSI, etc.)
- Prior treatment requirements ("must have progressed on X")
- ECOG performance status
- Organ function and comorbidity exclusions
- Geographic accessibility

Trials are scored 0-100 and the top matches get detailed eligibility assessments and personalized application guidance.

---

## Project Structure

```
clinical-trial-navigator/
├── main.py              # CLI entry point (interactive, query, demo)
├── navigator.py         # Core matching agent (Gemini-powered)
├── trial_fetcher.py     # ClinicalTrials.gov API v2 client
├── demo_notebook.ipynb  # Showcase notebook
├── requirements.txt
└── outputs/             # Generated reports
```

---

## Demo Scenarios

The `--demo` flag runs three preset cancer patient scenarios:

| Patient | Cancer Type | Key Features |
|---------|------------|--------------|
| Patient 1 | HER2+ metastatic breast cancer | Multi-line therapy, BRCA2+, SF Bay Area |
| Patient 2 | Stage IIB NSCLC | EGFR+, PD-L1 high, treatment-naive, NYC |
| Patient 3 | Relapsed pediatric B-ALL | CAR-T eligible, Houston/MD Anderson |

---

## Limitations & Disclaimer

⚕️ **This is for informational purposes only — not medical advice.** Always consult your oncologist before enrolling in a clinical trial. Your doctor can assess your full medical history, confirm eligibility, and provide referrals.

- AI scoring is assistive, not definitive — only the trial team can confirm eligibility
- ClinicalTrials.gov data may lag actual enrollment status
- The agent cannot assess lab values, imaging, or clinical data it doesn't have

---

## Author

**Mira Kapoor Wadehra** — AI Product Manager
[LinkedIn](https://linkedin.com/in/mira-wadehra)

Built from personal experience helping my family navigate clinical trials.

---

## License

MIT
