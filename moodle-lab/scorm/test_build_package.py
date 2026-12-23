"""The package is a valid SCORM 1.2 zip: manifest parses, every listed file is inside, and two builds are byte identical."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import build_package

HERE = Path(__file__).parent


class BuildPackage(unittest.TestCase):
    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp, "a.zip"), Path(tmp, "b.zip")
            build_package.build(str(HERE / "course.json"), str(first))
            build_package.build(str(HERE / "course.json"), str(second))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as z:
                names = set(z.namelist())
                root = ElementTree.fromstring(z.read("imsmanifest.xml"))
                listed = {el.get("href") for el in root.iter() if el.tag.endswith("}file")}
                self.assertTrue(listed and listed <= names)
                course = json.loads((HERE / "course.json").read_text(encoding="utf-8"))
                html = z.read("index.html").decode()
                self.assertEqual(html.count("<fieldset"), len(course["quiz"]))


if __name__ == "__main__":
    unittest.main()
