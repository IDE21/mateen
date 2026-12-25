#!/bin/bash
# Makes dist/Mateen-mac.dmg for Macs with an Apple chip. Run from core/, with llama.cpp's Mac release unpacked in engine/.
set -euo pipefail
version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
uv run --no-sync pyinstaller --noconfirm --windowed --name Mateen --icon packaging/mateen-mac.png --osx-bundle-identifier io.github.ide21.mateen \
  --collect-data mateen --collect-data pdfminer \
  --copy-metadata mateen --copy-metadata pdfplumber --copy-metadata pdfminer.six --copy-metadata pypdfium2 --copy-metadata cryptography \
  --copy-metadata cffi --copy-metadata charset-normalizer --copy-metadata pillow --copy-metadata pywebview \
  --copy-metadata openpyxl --copy-metadata python-docx --copy-metadata lxml \
  --exclude-module mateen.photos --exclude-module cv2 --exclude-module numpy packaging/start.py
app=dist/Mateen.app
# The engine goes in as it is, after PyInstaller, which would take its libraries apart.
mkdir "$app/Contents/Frameworks/engine"
cp -R engine/llama-server engine/*.dylib "$app/Contents/Frameworks/engine/"
# python-docx finds its templates through "docx/parts/..", and a Mac wants that folder to be there.
mkdir -p "$app/Contents/Frameworks/docx/parts" && touch "$app/Contents/Resources/docx/parts/.keep"
cp ../LICENSE "$app/Contents/Resources/LICENSE.txt"
cp engine/LICENSE* "$app/Contents/Resources/" 2>/dev/null || true
plist="$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
plutil -replace CFBundleDisplayName -string "متين" "$plist"
plutil -replace LSMinimumSystemVersion -string "14.0" "$plist"
codesign --force --deep --sign - "$app"  # no certificate: macOS asks the person to allow it
codesign --verify --deep --strict "$app"
rm -rf dist/disk && mkdir dist/disk
cp -R "$app" dist/disk/
ln -s /Applications dist/disk/Applications
hdiutil create -quiet -volname Mateen -srcfolder dist/disk -ov -format UDZO dist/Mateen-mac.dmg
du -m dist/Mateen-mac.dmg
