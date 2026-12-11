#!/bin/bash
# 개발자용: 배포 ZIP을 생성합니다. 일반 사용자는 실행할 필요가 없습니다.
set -euo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Darwin ]]; then echo "macOS에서만 빌드할 수 있습니다."; exit 1; fi
APP_NAME="네이버블로그태그입력기"
BUNDLE_ID="com.blogtag.naverinput.v7"
python3 -m venv .build-venv
source .build-venv/bin/activate
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --windowed --noconfirm --clean --name "$APP_NAME" \
  --osx-bundle-identifier "$BUNDLE_ID" --hidden-import Quartz --hidden-import objc \
  naver_blog_tag_mac.py
APP="dist/$APP_NAME.app"
mkdir -p release
ARCH="$(python -c 'import platform; print(platform.machine())')"
ZIP="release/NaverBlogTag-v7-mac-$ARCH.zip"
rm -f "$ZIP"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$ZIP"
echo "배포용 파일: $ZIP"
