"""Run isolated Quant Lab unit tests in the existing GitHub Tests workflow.

No production workflow configuration changes; fixtures use private temp roots.
"""
import io
import unittest
from pathlib import Path


def test_quantlab_research_suite():
    suite = unittest.defaultTestLoader.discover(
        str(Path(__file__).resolve().parents[1] / "quantlab" / "tests")
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    assert result.testsRun >= 35
    assert result.wasSuccessful(), stream.getvalue()
