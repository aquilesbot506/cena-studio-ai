"""Offline regression tests for malformed AI-generated editorial JSON."""
import importlib.util
import tempfile
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("pro_runner",Path(__file__).resolve().parents[1]/"tools/pro-runner.py")
runner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class RepairTests(unittest.TestCase):
    def test_repair_preserves_valid_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"direction.json"
            path.write_text('{"cuts": [1, 2], "duration": 30s}')
            attempts=[]
            def repair(detail):
                attempts.append(detail)
                path.write_text('{"cuts": [1, 2], "duration": 30}')
            data=runner.validate_with_repair(lambda:runner.read_editor_json(path),repair,"direction_invalid")
            self.assertEqual(data,{"cuts":[1,2],"duration":30})
            self.assertEqual(len(attempts),1)
            self.assertIn("linha",attempts[0])
    def test_invalid_json_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"direction.json"
            path.write_text('{"duration": NaN}')
            attempts=[]
            with self.assertRaises(runner.EditorialFailure) as failure:
                runner.validate_with_repair(lambda:runner.read_editor_json(path),attempts.append,"direction_invalid")
            self.assertEqual(failure.exception.code,"direction_invalid")
            self.assertEqual(len(attempts),2)
    def test_valid_json_needs_no_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"REVIEW.json"
            path.write_text('{"review":"ok"}')
            self.assertEqual(runner.validate_with_repair(lambda:runner.read_editor_json(path),lambda _:self.fail("unexpected repair"),"review_invalid"),{"review":"ok"})

if __name__=="__main__":
    unittest.main()
