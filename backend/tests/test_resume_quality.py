import unittest

from app.models.candidates import ResumeTimelineEntry
from app.services.resume_quality import audit_resume


class ResumeQualityTests(unittest.TestCase):
    def test_clean_resume_and_valid_same_employer_internship_do_not_block(self):
        text = """\
Education
Class 10: 2012
Class 12: 2014
B.Tech, 2014-2018
Work Experience
Software Intern at Acme, 2018-2019
Full-time Software Engineer at Acme, 2019-2023
Marks: 80%
"""

        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2014-2018"],
            parsed_experience=["Software Intern 2018-2019", "Software Engineer 2019-2023"],
        )

        self.assertEqual(findings, [])

    def test_candidate_without_resume_text_is_blocked(self):
        findings = audit_resume(
            "",
            parsed_education=["B.Tech"],
            parsed_experience=["Engineer"],
        )

        self.assertTrue(findings[0].blocks_evaluation)
        self.assertIn("No resume text", findings[0].issue)

    def test_flags_objective_numeric_future_and_education_errors_as_blockers(self):
        text = """\
Education
Class 10: 2024
Class 12: 2023
B.Tech, 2019-2022
CGPA: 11.4/10
Marks: 104%
Internship: 2027
Certificate: 2028
"""

        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2019-2022"],
            parsed_experience=["Internship 2027"],
        )
        blockers = {finding.issue for finding in findings if finding.blocks_evaluation}

        self.assertIn("CGPA/GPA is above 10.", blockers)
        self.assertIn("A percentage or performance metric exceeds 100%.", blockers)
        self.assertIn("An internship or certificate is dated in the future.", blockers)
        self.assertIn("Class 10 is dated after Class 12.", blockers)
        self.assertIn("A degree is dated before the Class 10 completion year.", blockers)

    def test_flags_concurrent_full_time_degrees_at_different_cities(self):
        text = """\
Education
Full-time B.Tech, City: Delhi 2023-2026
Full-time MBA, City: Mumbai 2023-2026
"""

        findings = audit_resume(text, parsed_education=["B.Tech", "MBA"])

        self.assertTrue(any(
            finding.blocks_evaluation
            and finding.issue == "Overlapping full-time degrees are listed in different cities."
            for finding in findings
        ))

    def test_city_after_parenthesized_dates_is_detected_with_trailing_full_time(self):
        text = """\
Education
B.Tech, ABC University, Delhi (2023-2026) - Full-time
MBA, XYZ Institute, Mumbai (2023-2026) - Full-time
"""

        findings = audit_resume(text, parsed_education=["B.Tech", "MBA"])

        self.assertTrue(any(
            finding.blocks_evaluation
            and finding.issue == "Overlapping full-time degrees are listed in different cities."
            for finding in findings
        ))

    def test_source_verified_timeline_catches_degrees_when_pdf_splits_locations_and_dates(self):
        text = """\
Education
B.Tech, ABC University, Delhi
2023-2026
Full-time
MBA, XYZ Institute, Mumbai
2023-2026
Full-time
"""
        timeline = [
            ResumeTimelineEntry(
                kind="education",
                start_year=2023,
                end_year=2026,
                institution="ABC University",
                city="Delhi",
                full_time=True,
                evidence="B.Tech, ABC University, Delhi 2023-2026 Full-time",
            ),
            ResumeTimelineEntry(
                kind="education",
                start_year=2023,
                end_year=2026,
                institution="XYZ Institute",
                city="Mumbai",
                full_time=True,
                evidence="MBA, XYZ Institute, Mumbai 2023-2026 Full-time",
            ),
        ]

        raw_findings = audit_resume(text, parsed_education=["B.Tech", "MBA"])
        self.assertTrue(any(
            finding.blocks_evaluation
            and finding.issue == "Overlapping full-time degrees are listed in different cities."
            for finding in raw_findings
        ))

        findings = audit_resume(
            text,
            parsed_education=["B.Tech", "MBA"],
            parsed_timeline=timeline,
        )

        self.assertTrue(any(
            finding.blocks_evaluation
            and finding.issue == "Overlapping full-time degrees are listed in different cities."
            for finding in findings
        ))

    def test_unverified_parsed_timeline_is_not_used_as_blocking_evidence(self):
        text = "Education\nB.Tech, ABC University, Delhi 2022-2026"
        timeline = [
            ResumeTimelineEntry(
                kind="education",
                start_year=2023,
                end_year=2026,
                institution="XYZ Institute",
                city="Mumbai",
                full_time=True,
                evidence="Full-time MBA at XYZ Institute, Mumbai 2023-2026",
            ),
        ]

        findings = audit_resume(text, parsed_education=["B.Tech"], parsed_timeline=timeline)

        self.assertFalse(any(finding.blocks_evaluation for finding in findings))

    def test_flags_concurrent_full_time_jobs_at_different_companies_and_cities(self):
        text = """\
Work Experience
Full-time Engineer at Alpha, City: Delhi 2023-2026
Full-time Manager at Beta, City: Mumbai 2023-2026
"""

        findings = audit_resume(text, parsed_experience=["Engineer", "Manager"])

        self.assertTrue(any(
            finding.blocks_evaluation
            and finding.issue == "Overlapping full-time jobs are listed at different companies and cities."
            for finding in findings
        ))

    def test_flags_experience_claim_that_exceeds_dated_roles(self):
        text = """\
Professional Experience
Software Engineer at Example Co, 2023-2025
Summary: 5+ years of professional experience
"""

        findings = audit_resume(text, parsed_experience=["Software Engineer 2023-2025"])

        self.assertTrue(any(
            finding.blocks_evaluation and "claims 5+ years" in finding.issue
            for finding in findings
        ))

    def test_fresher_conflicting_degree_and_technology_claims_are_blockers(self):
        text = """\
Summary: Fresher with 6 years as Senior Manager
Claimed Degree: B.Tech
Education
Class 10: 2016
B.Com: 2020
LangChain work: 2019
LangGraph experience: 8 years
"""

        findings = audit_resume(
            text,
            parsed_education=["B.Com"],
            parsed_experience=["Senior Manager"],
        )
        blockers = {finding.issue for finding in findings if finding.blocks_evaluation}

        self.assertIn("The stated degree conflicts with the Education section.", blockers)
        self.assertIn("Fresher status conflicts with senior-level experience claims.", blockers)
        self.assertTrue(any("langchain" in issue for issue in blockers))
        self.assertTrue(any("langgraph" in issue for issue in blockers))

    def test_duplicate_project_or_certificate_is_a_blocker(self):
        text = """\
Projects
Project: Inventory App - built with React
Project: Inventory App - built with Django
"""

        findings = audit_resume(text, parsed_education=["BSc"], parsed_experience=["Developer"])

        self.assertTrue(any(
            finding.blocks_evaluation and "duplicated" in finding.issue
            for finding in findings
        ))

    def test_invalid_contact_and_empty_marks_fields_are_flagged(self):
        text = """\
Education
B.Sc. 2019-2022
Work Experience
Engineer 2022-2025
Email: invalid@
Phone: 12345
Marks:
"""

        findings = audit_resume(
            text,
            parsed_education=["B.Sc 2019-2022"],
            parsed_experience=["Engineer 2022-2025"],
        )
        blockers = [finding.issue for finding in findings if finding.blocks_evaluation]

        self.assertIn("The resume contains a malformed email address.", blockers)
        self.assertIn("The listed phone number has fewer than 10 digits.", blockers)
        self.assertIn("A marks field is present but has no value.", {
            finding.issue for finding in findings
        })

    def test_formatting_warnings_do_not_block_evaluation(self):
        text = """\
Education
B.Sc. 2019-2022
Work Experience
Engineer 2022-2025
Project: experiance with tooling
"""

        findings = audit_resume(
            text,
            parsed_education=["B.Sc 2019-2022"],
            parsed_experience=["Engineer 2022-2025"],
        )

        self.assertTrue(any("spelling" in finding.issue.casefold() for finding in findings))
        self.assertFalse(any(finding.blocks_evaluation for finding in findings))

    # ── Answer Key (11–20) Regression Tests as of December 2026 ────────

    def test_answer_key_11_aditya_verma_clean(self):
        from datetime import date
        text = """\
Aditya Verma
aditya.verma@gmail.com
Education
Class 10 (CBSE): 2018
Class 12 (CBSE): 2020
B.Tech in Computer Science, NIT Jaipur (2020 - 2024) CGPA: 8.4/10
Experience
Software Engineer Intern at CodeWorks (Jun 2023 - Aug 2023)
- Built REST APIs with FastAPI and React
Software Engineer at TechNova (Jul 2024 - Present)
- 2 years of experience building Python and FastAPI microservices
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2020-2024"],
            parsed_experience=["Software Engineer 2024-Present"],
            candidate_name="Aditya Verma",
            candidate_email="aditya.verma@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        self.assertEqual([f for f in findings if f.blocks_evaluation], [])

    def test_answer_key_12_nisha_gupta_flawed_one_year_btech(self):
        from datetime import date
        text = """\
Nisha Gupta
nisha.gupta@gmail.com
Education
Class 10: 2022
Class 12: 2024
B.Tech in Computer Science, ABC University (2024 - 2025)
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2024-2025"],
            parsed_experience=[],
            candidate_name="Nisha Gupta",
            candidate_email="nisha.gupta@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("B.Tech/B.E. duration" in issue for issue in blockers))

    def test_answer_key_13_farhan_ali_clean_lateral_entry_diploma(self):
        from datetime import date
        text = """\
Farhan Ali
farhan.ali@gmail.com
Education
Class 10 (SSC): 2018
Diploma in Computer Engineering (2018 - 2021)
B.Tech in Computer Science (Lateral Entry), XYZ University (2021 - 2024)
Experience
Junior Backend Developer at CloudMint (Jul 2024 - Present)
"""
        findings = audit_resume(
            text,
            parsed_education=["Diploma 2018-2021", "B.Tech 2021-2024"],
            parsed_experience=["Junior Backend Developer 2024-Present"],
            candidate_name="Farhan Ali",
            candidate_email="farhan.ali@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        self.assertEqual([f for f in findings if f.blocks_evaluation], [])

    def test_answer_key_14_pooja_bansal_flawed_exp_claim_and_reversed_internship(self):
        from datetime import date
        text = """\
Pooja Bansal
pooja.bansal@gmail.com
Summary
Software Engineer with 6 years of experience in backend systems.
Education
Class 10: 2018
Class 12: 2020
B.Tech in IT (2020 - 2024)
Experience
Junior Developer at SoftLeaf (Jan 2025 - Jan 2026)
Data Intern at ByteCraft (Aug 2024 - Feb 2024)
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2020-2024"],
            parsed_experience=["Junior Developer 2025-2026", "Data Intern"],
            candidate_name="Pooja Bansal",
            candidate_email="pooja.bansal@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("ends before it starts" in issue for issue in blockers))
        self.assertTrue(any("claims 6+ years" in issue for issue in blockers))

    def test_answer_key_15_siddharth_joshi_flawed_dob_and_mtech_before_class12(self):
        from datetime import date
        text = """\
Siddharth Joshi
siddharth.joshi@gmail.com
Date of Birth: 15/06/2014
Education
Class 10: 2020
Class 12: 2022
B.E. in Computer Science (2022 - 2026)
M.Tech in AI (2020 - 2022)
"""
        findings = audit_resume(
            text,
            parsed_education=["M.Tech 2020-2022", "B.E. 2022-2026"],
            parsed_experience=[],
            candidate_name="Siddharth Joshi",
            candidate_email="siddharth.joshi@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("implausibly young" in issue or "age (12)" in issue for issue in blockers))
        self.assertTrue(any("M.Tech/M.E." in issue and "before Class 12" in issue for issue in blockers))
        self.assertTrue(any("M.Tech/M.E." in issue and "before B.Tech/B.E." in issue for issue in blockers))

    def test_answer_key_16_ritika_sen_clean_explained_career_break(self):
        from datetime import date
        text = """\
Ritika Sen
ritika.sen@gmail.com
Education
Class 10: 2014
Class 12: 2016
B.Tech in Computer Science (2016 - 2020)
Experience
Software Engineer at FinCore (Jul 2020 - Jun 2022)
Career Break (Jul 2022 - Dec 2023) - Family caregiving
Senior Software Engineer at PayNest (Jan 2024 - Present)
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2016-2020"],
            parsed_experience=["Software Engineer 2020-2022", "Senior Software Engineer 2024-Present"],
            candidate_name="Ritika Sen",
            candidate_email="ritika.sen@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        self.assertEqual([f for f in findings if f.blocks_evaluation], [])

    def test_answer_key_17_harsh_tiwari_flawed_multiple_contradictions(self):
        from datetime import date
        text = """\
Harsh Tiwari
rohit.sharma@gmail.com
Summary
Final year B.Tech student with 9.6 CGPA passionate about AI and web development.
Education
Class 10: 2021
Class 12: 2023
BCA, City College (2023 - May 2026) CGPA: 7.1/10
Projects
Smart Inventory System - built by Karan Malhotra using Python and Flask
"""
        findings = audit_resume(
            text,
            parsed_education=["BCA 2023-2026"],
            parsed_experience=[],
            candidate_name="Resume 17 Harsh Tiwari",
            candidate_email="rohit.sharma@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("degree conflicts" in issue for issue in blockers))
        self.assertTrue(any("CGPA/GPA in summary" in issue for issue in blockers))
        self.assertTrue(any("final-year" in issue for issue in blockers))
        self.assertTrue(any("different person" in issue for issue in blockers))
        self.assertTrue(any("Karan Malhotra" in issue for issue in blockers))

    def test_answer_key_18_neha_choudhary_clean_part_time_during_mca(self):
        from datetime import date
        text = """\
Neha Choudhary
neha.choudhary@gmail.com
Education
Class 10: 2020
Class 12: 2022
BCA, State University (2022 - 2025) CGPA: 8.1/10
Master of Computer Applications (MCA) - Marudhar University (2025 - 2027) CGPA: 8.65/10
Experience
Part-time ML Research Assistant at Marudhar AI Lab (Aug 2025 - Present)
- Working on Python and Scikit-learn experiments
"""
        findings = audit_resume(
            text,
            parsed_education=["BCA 2022-2025", "MCA 2025-2027"],
            parsed_experience=["Part-time ML Research Assistant 2025-Present"],
            candidate_name="Neha Choudhary",
            candidate_email="neha.choudhary@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        self.assertEqual(findings, [])

    def test_answer_key_19_manish_yadav_flawed_age_tech_launch_and_internship(self):
        from datetime import date
        text = """\
Manish Yadav
manish.yadav@gmail.com
Age: 23
Summary
Backend developer with 25 years of Java experience.
Education
Class 10: 2020
Class 12: 2022
B.Tech in CSE (2022 - 2026)
Experience
AI Intern at AlphaLabs (Jan 2021 - Dec 2021)
- Built chatbot using ChatGPT and GPT-4 for customer queries
Certifications
Certificate: Prompt Engineering with GPT-4 (2021)
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Tech 2022-2026"],
            parsed_experience=["AI Intern 2021"],
            candidate_name="Manish Yadav",
            candidate_email="manish.yadav@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("25 years of Java" in issue for issue in blockers))
        self.assertTrue(any("chatgpt" in issue and "predates" in issue for issue in blockers))
        self.assertTrue(any("gpt-4" in issue and "predates" in issue for issue in blockers))
        self.assertTrue(any("internship" in issue.casefold() and "Class 12" in issue for issue in blockers))

    def test_answer_key_20_simran_kaur_clean_distance_mba_with_job(self):
        from datetime import date
        text = """\
Simran Kaur
simran.kaur@gmail.com
Education
Class 10: 2016
Class 12: 2018
B.Com (2018 - 2021)
MBA (Distance / Part-time), IGNOU (2023 - 2025)
Experience
Full-time Business Analyst at ApexCorp (Jul 2021 - Present)
"""
        findings = audit_resume(
            text,
            parsed_education=["B.Com 2018-2021", "MBA 2023-2025"],
            parsed_experience=["Business Analyst 2021-Present"],
            candidate_name="Simran Kaur",
            candidate_email="simran.kaur@gmail.com",
            reference_date=date(2026, 12, 31),
        )
        self.assertEqual([f for f in findings if f.blocks_evaluation], [])

    def test_inconsistent_class10_to_class12_one_year_gap_blocked(self):
        from datetime import date
        text = """\
Education
Class 10: 2024
Class 12: 2025
"""
        findings = audit_resume(
            text,
            parsed_education=["Class 10", "Class 12"],
            parsed_experience=[],
            reference_date=date(2026, 12, 31),
        )
        blockers = [f.issue for f in findings if f.blocks_evaluation]
        self.assertTrue(any("Class 10 (2024) and Class 12 (2025)" in issue for issue in blockers))


if __name__ == "__main__":
    unittest.main()
