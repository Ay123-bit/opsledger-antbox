import unittest
from app.policies import document, check_excerpt, grounded_excerpt, citation

class GroundingTests(unittest.TestCase):
    def test_exact_excerpt(self):
        doc=document("ADD-01")
        self.assertTrue(check_excerpt(doc["id"],doc["text"],doc["section"]))
        self.assertIn(citation(doc["id"]),grounded_excerpt(doc))

    def test_changed_number(self):
        doc=document("ADD-01")
        self.assertFalse(check_excerpt(doc["id"],doc["text"].replace("10%","99%"),doc["section"]))

    def test_wrong_section(self):
        doc=document("ADD-01")
        self.assertFalse(check_excerpt(doc["id"],doc["text"],"9.9"))
