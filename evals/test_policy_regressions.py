import unittest
from app.agent import chat
from app.db import connect, initialize

class PolicyRegressionTests(unittest.TestCase):
    def setUp(self):
        self.db=connect(":memory:")
        initialize(self.db)

    def tearDown(self):
        self.db.close()

    def test_regional_returns(self):
        reply=chat(self.db,{},"What is the regional returns policy?")["reply"]
        self.assertIn("REG-01",reply)

    def test_manufacturing_coverage(self):
        reply=chat(self.db,{},"When do manufacturing defects qualify for coverage?")["reply"]
        self.assertIn("WAR-01",reply)
