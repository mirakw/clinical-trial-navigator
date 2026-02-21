"""
Clinical Trial Navigator
=========================
AI agent that matches cancer patients to clinical trials and provides
step-by-step application guidance.

Usage:
    python main.py                # Interactive mode
    python main.py --query "..."  # Direct query
    python main.py --demo         # Run demo scenarios

Author: Mira Kapoor Wadehra
"""

import os
import argparse
import json

from dotenv import load_dotenv
load_dotenv()

from navigator import TrialNavigator


DEMO_PATIENTS = [
    {
        "name": "Demo 1 — Advanced Breast Cancer",
        "description": """
            52 year old female diagnosed with HER2-positive metastatic breast cancer.
            Stage IV, metastasized to bone and liver. Previously treated with
            trastuzumab + pertuzumab + docetaxel (progressed after 8 months), then
            T-DM1 (progressed after 5 months). Currently on capecitabine + lapatinib.
            ECOG performance status 1. Located in San Francisco, CA.
            Has BRCA2 mutation. Interested in immunotherapy combinations or
            novel HER2-targeted agents. Willing to travel within California.
        """,
    },
    {
        "name": "Demo 2 — Early Stage Lung Cancer",
        "description": """
            67 year old male, recently diagnosed with stage IIB non-small cell
            lung cancer (adenocarcinoma). EGFR mutation positive (exon 19 deletion).
            PD-L1 expression 60%. No prior cancer treatment yet — just diagnosed.
            ECOG 0, otherwise healthy except controlled hypertension.
            Located in New York City. Wants to explore targeted therapy trials
            before standard chemo.
        """,
    },
    {
        "name": "Demo 3 — Relapsed Pediatric Leukemia",
        "description": """
            8 year old male with relapsed B-cell acute lymphoblastic leukemia (ALL).
            First relapse after 2 years of standard treatment (COG protocol).
            Currently in second remission after reinduction chemotherapy.
            Looking for consolidation options including CAR-T cell therapy trials.
            Located in Houston, TX near MD Anderson. Parents want to explore
            all available options.
        """,
    },
]


def run_interactive():
    """Interactive mode."""
    print("\n" + "=" * 60)
    print("  🏥 Clinical Trial Navigator")
    print("  AI-Powered Clinical Trial Matching for Cancer Patients")
    print("=" * 60)
    print()
    print("  Describe your (or your loved one's) situation.")
    print("  Include as much as you can:")
    print("    • Cancer type and stage")
    print("    • Age and sex")
    print("    • Prior treatments")
    print("    • Known biomarkers (HER2+, EGFR, PD-L1, etc.)")
    print("    • Your location")
    print("    • Preferences (treatment type, willingness to travel)")
    print()
    print("  Type below (press Enter twice when done):")
    print("  " + "-" * 50)

    lines = []
    while True:
        line = input("  ")
        if line.strip() == "" and lines and lines[-1].strip() == "":
            break
        lines.append(line)

    description = "\n".join(lines).strip()
    if not description:
        print("  No input. Exiting.")
        return

    nav = TrialNavigator()
    profile, matches, report = nav.run(description, top_k=5)
    print(report)
    _save_results(profile, matches, report)


def run_query(query: str):
    """Direct query mode."""
    nav = TrialNavigator()
    profile, matches, report = nav.run(query, top_k=5)
    print(report)
    _save_results(profile, matches, report)


def run_demo():
    """Run demo with preset patients."""
    print("\n" + "=" * 60)
    print("  🏥 Clinical Trial Navigator — Demo")
    print("  Running 3 sample cancer patient scenarios")
    print("=" * 60)

    nav = TrialNavigator()

    for i, patient in enumerate(DEMO_PATIENTS):
        print(f"\n\n{'█' * 60}")
        print(f"  {patient['name']}")
        print(f"{'█' * 60}")

        profile, matches, report = nav.run(patient["description"], top_k=5)
        print(report)

        os.makedirs("outputs", exist_ok=True)
        slug = f"demo_patient_{i+1}"
        with open(f"outputs/{slug}_report.txt", "w") as f:
            f.write(report)
        with open(f"outputs/{slug}_data.json", "w") as f:
            json.dump({
                "profile": profile.__dict__,
                "matches": [m.__dict__ for m in matches],
            }, f, indent=2, default=str)

    print(f"\n  ✅ Demo complete. Reports saved to ./outputs/")


def _save_results(profile, matches, report):
    """Save report and structured data."""
    os.makedirs("outputs", exist_ok=True)
    slug = (profile.cancer_type or profile.condition).replace(" ", "_").lower()[:30]

    with open(f"outputs/{slug}_report.txt", "w") as f:
        f.write(report)
    print(f"\n  📄 Report saved to outputs/{slug}_report.txt")

    with open(f"outputs/{slug}_data.json", "w") as f:
        json.dump({
            "profile": profile.__dict__,
            "matches": [m.__dict__ for m in matches],
        }, f, indent=2, default=str)
    print(f"  📊 Data saved to outputs/{slug}_data.json")


def main():
    parser = argparse.ArgumentParser(
        description="Clinical Trial Navigator — AI-powered trial matching for cancer patients"
    )
    parser.add_argument("--query", "-q", type=str, help="Patient description")
    parser.add_argument("--demo", action="store_true", help="Run demo scenarios")
    parser.add_argument("--top-k", type=int, default=5, help="Number of matches (default: 5)")

    args = parser.parse_args()

    if args.demo:
        run_demo()
    elif args.query:
        run_query(args.query)
    else:
        run_interactive()


if __name__ == "__main__":
    main()
