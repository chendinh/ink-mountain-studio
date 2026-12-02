#!/bin/zsh
# Build "Ink Mountain Studio.app" (a launcher for this project folder) and put it in ~/Applications.
# Re-run after moving the project folder. Usage: ./tools/make_app.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Applications/Ink Mountain Studio.app"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "Chưa có .venv – chạy ./run.sh một lần trước"; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# --- icon: red seal with 墨 ---
TMP="$(mktemp -d)"
"$PY" - "$TMP/icon.png" <<'EOF'
import sys
from PIL import Image, ImageDraw, ImageFont
S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((90, 90, S - 90, S - 90), radius=190, fill=(168, 67, 47, 255))
d.rounded_rectangle((150, 150, S - 150, S - 150), radius=140, outline=(246, 228, 210, 255), width=14)
font = None
for f in ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
          "/System/Library/Fonts/Hiragino Sans GB.ttc", "/Library/Fonts/Arial Unicode.ttf",
          "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"]:
    try:
        font = ImageFont.truetype(f, 560); break
    except OSError:
        pass
d.text((S / 2, S / 2 + 10), "墨", font=font, fill=(255, 245, 232, 255), anchor="mm")
im.save(sys.argv[1])
EOF
mkdir "$TMP/icon.iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$TMP/icon.png" --out "$TMP/icon.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$TMP/icon.png" --out "$TMP/icon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$TMP/icon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$TMP"

# --- launcher ---
cat > "$APP/Contents/MacOS/InkMountain" <<EOF
#!/bin/zsh
cd "$ROOT"
mkdir -p logs
exec "$PY" desktop.py >> logs/app.log 2>&1
EOF
chmod +x "$APP/Contents/MacOS/InkMountain"

cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Ink Mountain Studio</string>
  <key>CFBundleDisplayName</key><string>Ink Mountain Studio</string>
  <key>CFBundleIdentifier</key><string>studio.inkmountain.app</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>InkMountain</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF

touch "$APP"
echo "✓ Đã tạo: $APP"
echo "  Mở Finder → Applications (thư mục người dùng) → kéo Ink Mountain Studio vào Dock."
