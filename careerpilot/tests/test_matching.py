import unittest

from app.matching import evaluate


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.profile = {
            "name": "Soham Khan",
            "graduation_year": 2028,
            "degree": "B.Tech",
            "branch": "Electronics and Communication Engineering",
            "academic_score": None,
            "academic_score_type": "CGPA",
            "skills": ["Python", "C/C++", "Embedded C", "ANSYS HFSS", "FPGA"],
            "preferred_locations": ["Kolkata", "Remote"],
            "interests": ["RF and Microwave Engineering", "Embedded and Electronics"],
        }

    def test_green_when_mandatory_requirements_match(self):
        details = {
            "title": "RF Engineering Intern",
            "description": "Antenna simulation internship",
            "category": "RF",
            "status": "open",
            "eligible_graduation_years": [2028],
            "required_degree": "B.Tech",
            "eligible_branches": ["ECE"],
            "minimum_academic_score": None,
            "required_skills": ["Python", "ANSYS HFSS"],
            "stipend": "Specified by employer",
            "location": "Kolkata",
            "deadline": "2099-12-31",
        }
        label, reason, score, notes, missing = evaluate(details, self.profile)
        self.assertEqual(label, "GREEN")
        self.assertGreaterEqual(score, 75)
        self.assertEqual(missing, [])
        self.assertIn("eligible", reason.casefold())

    def test_red_for_explicit_graduation_year_mismatch(self):
        details = {
            "title": "Embedded Intern",
            "description": "Embedded C",
            "category": "Embedded",
            "status": "open",
            "eligible_graduation_years": [2027],
            "required_degree": "B.Tech",
            "eligible_branches": ["ECE"],
            "minimum_academic_score": None,
            "required_skills": ["Embedded C"],
            "stipend": "Unpaid",
            "location": "Kolkata",
            "deadline": "2099-12-31",
        }
        label, _, score, _, _ = evaluate(details, self.profile)
        self.assertEqual(label, "RED")
        self.assertLess(score, 100)

    def test_unknown_academic_score_needs_confirmation(self):
        details = {
            "title": "FPGA Intern",
            "description": "RTL",
            "category": "VLSI",
            "status": "open",
            "eligible_graduation_years": [],
            "required_degree": "Not specified",
            "eligible_branches": [],
            "minimum_academic_score": 8.0,
            "required_skills": ["FPGA"],
            "stipend": "Not specified",
            "location": "Remote",
            "deadline": "Not specified",
        }
        label, reason, _, _, missing = evaluate(details, self.profile)
        self.assertEqual(label, "YELLOW")
        self.assertIn("minimum academic score", reason.casefold())
        self.assertEqual(missing, [])

    def test_missing_skill_is_reported_without_rejecting_by_default(self):
        details = {
            "title": "AI Intern",
            "description": "TensorFlow and Python",
            "category": "AI/ML",
            "status": "open",
            "eligible_graduation_years": [],
            "required_degree": "Not specified",
            "eligible_branches": [],
            "minimum_academic_score": None,
            "required_skills": ["TensorFlow", "Rust"],
            "stipend": "Not specified",
            "location": "Remote",
            "deadline": "2099-12-31",
        }
        label, _, _, _, missing = evaluate(details, self.profile)
        self.assertIn("YELLOW", (label,))
        self.assertIn("Rust", missing)


if __name__ == "__main__":
    unittest.main()
