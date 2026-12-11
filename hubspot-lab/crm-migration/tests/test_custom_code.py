"""Offline tests for the custom code workflow action in hubspot-lab/custom-code/normalise_contact.py."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "custom-code"))
import normalise_contact as action  # noqa: E402


def run(**fields):
    return action.main({"inputFields": fields})["outputFields"]


class CustomCodeAction(unittest.TestCase):
    def test_a_clean_contact_comes_back_tidy_and_unflagged(self):
        out = run(email="ana@example.com", phone="0917 555 0101", firstname="ANA", lastname="reyes")
        self.assertEqual(out, {"clean_phone": "+639175550101", "clean_firstname": "Ana", "clean_lastname": "Reyes", "needs_review": ""})

    def test_a_bad_email_and_an_unusable_phone_are_flagged(self):
        out = run(email="dan.lim@example", phone="12", firstname="Dan", lastname="Lim")
        self.assertEqual(out["needs_review"], "email,phone")
        self.assertEqual(out["clean_phone"], "")

    def test_a_blank_phone_is_not_a_problem(self):
        self.assertEqual(run(email="a@example.com", phone="")["needs_review"], "")

    def test_the_output_has_the_shape_a_workflow_reads(self):
        result = action.main({"inputFields": {"email": "a@example.com"}})
        self.assertEqual(list(result), ["outputFields"])
        self.assertTrue(all(isinstance(v, str) for v in result["outputFields"].values()))

    def test_missing_input_fields_do_not_crash(self):
        self.assertEqual(action.main({})["outputFields"]["needs_review"], "email")


class PastedActionMatchesTheMigrationRules(unittest.TestCase):
    """workflow_action.py is the single file pasted into HubSpot, so it carries its own copy of the rules."""

    CASES = [
        {"email": "ana@example.com", "phone": "0917 555 0101", "firstname": "ANA", "lastname": "reyes"},
        {"email": "dan.lim@example", "phone": "12", "firstname": "Dan", "lastname": "Lim"},
        {"email": "MAILTO:Bea@Example.com", "phone": "+63 917 555 0102", "firstname": "  bea   marie ", "lastname": "SANTOS"},
        {"email": "a@example.com", "phone": "9175550103", "firstname": "", "lastname": "McDonald"},
        {"email": "", "phone": "0063 917 555 0104"},
        {},
    ]

    def test_both_versions_return_the_same_outputs(self):
        import workflow_action as pasted
        for fields in self.CASES:
            self.assertEqual(pasted.main({"inputFields": fields}), action.main({"inputFields": fields}), fields)


if __name__ == "__main__":
    unittest.main(verbosity=1)
