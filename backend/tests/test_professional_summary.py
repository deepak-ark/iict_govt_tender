from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app.services.professional_summary import generate_professional_summary


class ProfessionalSummaryTests(TestCase):
    def test_generates_summary_from_skill_names_and_levels(self):
        skills = [
            SimpleNamespace(name="Blender", proficiency=SimpleNamespace(value="advanced")),
            SimpleNamespace(name="Python", proficiency=SimpleNamespace(value="intermediate")),
        ]
        with patch("app.services.professional_summary.AIGateway") as gateway:
            gateway.return_value.complete_json.return_value = {
                "summary": "Creative technology student skilled in Blender and Python."
            }
            result = generate_professional_summary(skills)

        self.assertEqual(result, "Creative technology student skilled in Blender and Python.")
        prompt = gateway.return_value.complete_json.call_args.args[1]
        self.assertIn('"name": "Blender"', prompt)
        self.assertIn('"proficiency": "advanced"', prompt)

    def test_requires_at_least_one_saved_skill(self):
        with self.assertRaisesRegex(ValueError, "Add and save at least one"):
            generate_professional_summary([])
