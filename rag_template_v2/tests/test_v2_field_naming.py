import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# V1 drift that must not reappear in active Python modules.
FORBIDDEN_SUBSTRINGS = [
    "domain_keywords",
    "full_text_location",
]


class TestV2FieldNaming(unittest.TestCase):
    def test_python_sources_avoid_v1_field_names(self) -> None:
        paths = [
            p
            for p in ROOT.rglob("*.py")
            if "__pycache__" not in p.parts and p.name != "test_v2_field_naming.py"
        ]
        offenders: list[str] = []
        for path in sorted(paths):
            text = path.read_text(encoding="utf-8")
            for bad in FORBIDDEN_SUBSTRINGS:
                if bad in text:
                    offenders.append(f"{path.relative_to(ROOT)}: contains {bad!r}")
        self.assertEqual(
            offenders,
            [],
            "Remove V1 field names from active modules:\n" + "\n".join(offenders),
        )


if __name__ == "__main__":
    unittest.main()
