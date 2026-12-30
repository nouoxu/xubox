PATH := /usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin:$(PATH)
export PATH

XU_DEV_ROOT ?= $(if $(wildcard ../xu/bin/xu),$(abspath ../xu),$(abspath ../../ripetap/xu))
XU_CACHE ?= /tmp/xubox_xu_cache
# XU_NO_SLP=1 avoids ARM64 SLP miscompilation in ui/widgets
ifneq ($(wildcard $(XU_DEV_ROOT)/bin/xu),)
XU ?= $(XU_DEV_ROOT)/bin/xu
XU_ENV := XU_ROOT="$(XU_DEV_ROOT)" XU_STDLIB_ROOT="$(XU_DEV_ROOT)/src" XU_CACHE="$(XU_CACHE)" XU_NO_SLP=1
else
XU ?= xu
XU_ENV := XU_CACHE="$(XU_CACHE)" XU_NO_SLP=1
endif

.PHONY: check linux build app win linux-app macos-universal-cli package all test test-vm run clean

check:
	$(XU_ENV) $(XU) check .

linux:
	@mkdir -p dist
	@rm -f dist/xubox-linux-arm64 dist/xubox-linux-x64
	$(XU_ENV) $(XU) build . --target linux-arm64 -o dist/xubox-linux-arm64
	$(XU_ENV) $(XU) build . --target linux-x64 -o dist/xubox-linux-x64

build: linux
	@rm -f xubox
	$(XU_ENV) $(XU) build . -o xubox
	codesign --force --sign - --entitlements brand/xubox.entitlements xubox

app: linux
	@rm -rf XuBox.app
	$(XU_ENV) $(XU) build . --desktop --no-webview -o XuBox.app
	@mkdir -p XuBox.app/Contents/Resources
	@cp dist/xubox-linux-arm64 XuBox.app/Contents/Resources/xubox-linux-arm64
	@cp config.xun XuBox.app/Contents/Resources/config.xun
	@chmod +x XuBox.app/Contents/Resources/xubox-linux-arm64
	/usr/libexec/PlistBuddy -c "Delete :NSAppSleepDisabled" XuBox.app/Contents/Info.plist 2>/dev/null || true
	/usr/libexec/PlistBuddy -c "Add :NSAppSleepDisabled bool true" XuBox.app/Contents/Info.plist
	codesign --force --sign - --entitlements brand/xubox.entitlements --identifier org.xulang.XuBox XuBox.app

win:
	@mkdir -p dist
	@rm -f dist/xubox-windows-x64.exe dist/xubox-windows-arm64.exe dist/XuBox.exe
	$(XU_ENV) $(XU) build . --target windows-x64 -o dist/xubox-windows-x64.exe
	$(XU_ENV) $(XU) build . --target windows-arm64 -o dist/xubox-windows-arm64.exe
	$(XU_ENV) $(XU) build . --target windows-x64 --desktop --no-webview -o dist/XuBox.exe

linux-app:
	@mkdir -p dist
	@rm -f dist/xubox-desktop-linux-x64 dist/xubox-desktop-linux-arm64
	$(XU_ENV) $(XU) build . --target linux-x64 --desktop --no-webview -o dist/xubox-desktop-linux-x64
	$(XU_ENV) $(XU) build . --target linux-arm64 --desktop --no-webview -o dist/xubox-desktop-linux-arm64

package:
	python3 scripts/package.py --target host --cli --desktop --archive

macos-universal-cli:
	@mkdir -p dist
	@rm -f dist/xubox-macos-arm64 dist/xubox-macos-x64
	$(XU_ENV) $(XU) build . --target macos-arm64 -o dist/xubox-macos-arm64
	$(XU_ENV) $(XU) build . --target macos-x64 -o dist/xubox-macos-x64
	codesign --force --sign - --entitlements brand/xubox.entitlements dist/xubox-macos-arm64
	codesign --force --sign - --entitlements brand/xubox.entitlements dist/xubox-macos-x64

all: check build app win macos-universal-cli

test: build
	./xubox selftest

test-vm: build
	./xubox selftest --with-vm

run: app
	open ./XuBox.app

clean:
	rm -rf xubox XuBox.app dist build
