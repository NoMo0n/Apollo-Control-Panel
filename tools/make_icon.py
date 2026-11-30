"""Export the Saturn V app icon as PNG for packaging (PyInstaller converts it
to .ico on Windows and .icns on macOS). Run by the build scripts."""
import os
import sys

from PySide6.QtGui import QGuiApplication

app = QGuiApplication(sys.argv[:1])
import logo  # noqa: E402  (needs the QGuiApplication first)

out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_assets")
os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, "app_icon.png")
logo.render(logo.APP_ICON_SVG, 1024, 1024).save(path)
print(path)
