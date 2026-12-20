# PyInstaller recipe: one folder bundle with a windowed GUI executable and a console "tei" executable.
# Build from the repository root:  pyinstaller --noconfirm --clean packaging/TextEvidenceInspector.spec
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)
from textevidence import APP_VERSION  # noqa: E402

APP = "Text Evidence Inspector"
datas = [(os.path.join(ROOT, "textevidence", "locales"), "textevidence/locales"),
         (os.path.join(ROOT, "textevidence", "data"), "textevidence/data")]
hidden = ["textevidence.gui.app", "textevidence.gui.dialogs", "textevidence.gui.selftest",
          "textevidence.documents.ooxml", "textevidence.documents.odf", "textevidence.documents.pages",
          "textevidence.documents.gdocs"]
excludes = ["torch", "transformers", "synthid_text", "numpy", "pandas", "matplotlib", "PIL", "scipy",
            "IPython", "pytest"]

a = Analysis([os.path.join(ROOT, "packaging", "entry.py")], pathex=[ROOT], datas=datas, hiddenimports=hidden,
             excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
target_arch = os.environ.get("TEI_TARGET_ARCH") or None

gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="TextEvidenceInspector", console=False,
          target_arch=target_arch, codesign_identity=None, upx=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="tei", console=True,
          target_arch=target_arch, codesign_identity=None, upx=False)
coll = COLLECT(gui, cli, a.binaries, a.datas, name="TextEvidenceInspector", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{APP}.app", bundle_identifier="io.github.itriskmgr.textevidenceinspector",
                 version=APP_VERSION,
                 info_plist={
                     "CFBundleName": APP, "CFBundleDisplayName": APP,
                     "CFBundleShortVersionString": APP_VERSION, "CFBundleVersion": APP_VERSION,
                     "CFBundleDevelopmentRegion": "en", "CFBundleLocalizations": ["en", "fr"],
                     "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0",
                     "NSHumanReadableCopyright": "Apache License 2.0",
                     "LSApplicationCategoryType": "public.app-category.utilities",
                 })
