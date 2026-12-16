"""Run the unit tests. They use no network and no AI model.
By default they run against tests/fixtures/ches_facts.test.json (a SYNTHETIC facts file: every identifier and figure in it is fake),
so they pass on a fresh clone with no private data. To run them against the real facts file, set CHES_FACTS_FILE yourself (a few
tests that assert the synthetic figures will then fail; that is expected, and is why the default is the synthetic file).
Usage: python tools/run_tests.py [unittest args]"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(os.environ)
env.setdefault("CHES_FACTS_FILE", os.path.join(ROOT, "tests", "fixtures", "ches_facts.test.json"))
env.setdefault("RADAR_LLM", "claude")
args = sys.argv[1:] or ["discover", "-s", "tests", "-p", "test_*.py"]
sys.exit(subprocess.call([sys.executable, "-W", "ignore", "-m", "unittest"] + args, cwd=ROOT, env=env))
