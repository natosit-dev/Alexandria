"""Exercise sidebar navigation and the existing library through the UI, offline."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from alexandria import directory_workbench as w, library_workspace as ui
from alexandria.library import Library
from alexandria import acquire, discover, index

APP = str(Path(__file__).resolve().parents[1] / "directory_app.py")

class LibraryWorkspaceTests(TestCase):
    def test_local_library_and_return_to_directory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            lib = Library(root, create=True)
            artifact = Path(tmp) / "guide.md"
            artifact.write_text("Example conformance guidance", encoding="utf-8")
            with lib.writer():
                acquire.import_local(lib, artifact)
                index.rebuild(lib)
            with patch.object(w, "observe") as net, patch.object(discover, "discover") as registry:
                app = AppTest.from_file(APP).run(timeout=30)
                self.assertFalse(app.exception)
                app.sidebar.radio[0].set_value("Library catalog").run(timeout=30)
                app.sidebar.text_input[0].set_value(str(root)).run(timeout=30)
                self.assertFalse(app.exception)
                self.assertTrue(any(m.label=="Preserved artifacts" and m.value=="1" for m in app.metric))
                app.sidebar.radio[0].set_value("Search standards").run(timeout=30)
                self.assertFalse(app.exception)
                next(t for t in app.text_input if t.label=="Search phrase").set_value("conformance")
                next(b for b in app.button if b.label=="Search library").click().run(timeout=30)
                self.assertFalse(app.exception)
                self.assertTrue(any("1 results" in m.value for m in app.markdown))
                app.sidebar.radio[0].set_value("Discover & acquire").run(timeout=30)
                self.assertFalse(app.exception)
                self.assertTrue(next(b for b in app.button if b.label=="Discover published releases"))
                app.sidebar.radio[0].set_value("Library maintenance").run(timeout=30)
                self.assertFalse(app.exception)
                next(b for b in app.button if b.label=="Verify stored artifact hashes").click().run(timeout=30)
                self.assertFalse(app.exception)
                self.assertTrue(any("1 / 1 artifacts verified" in m.value for m in app.markdown))
                app.sidebar.radio[0].set_value("Directory workbench").run(timeout=30)
                self.assertFalse(app.exception)
                self.assertEqual(len(app.tabs),5)
                net.assert_not_called()
                registry.assert_not_called()
