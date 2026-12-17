#!/usr/bin/env bash
# Assemble a release APK without access to the signing key.
set -euo pipefail
cd "$(dirname "$0")"
android_dir=$PWD
client=$(dirname "$android_dir")
work=$android_dir/build
mkdir -p "$work"
cd "$work"

download() {
    local url=$1 file=$2 digest=$3
    if [[ ! -f "$file" ]] || ! echo "$digest  $file" | sha256sum --status -c; then
        curl -fLsS --retry 3 "$url" -o "$file.part"
        echo "$digest  $file.part" | sha256sum -c
        mv "$file.part" "$file"
    fi
}
upstream=https://github.com/FujiNetWIFI/fujinet-go-intv
rev=1835b737888432f950f9958e4aa9342b52c9052f
download "https://codeload.github.com/FujiNetWIFI/fujinet-go-intv/tar.gz/$rev" upstream.tar.gz 0cb4d48df95f15a965a4a0d78e6dd4e2d47a2d05318fcccbf55c25e3fc7e6c53
download "$upstream/releases/download/v1.0.14/fujinet-go-intv-v1.0.14.apk" upstream.apk 688d5294096e474476b9a8571fd47a23b96929aa58ed37b52586fd2beab17bd2
mkdir -p project
cd project
tar -xzf ../upstream.tar.gz --strip-components=1
main=app/src/main
assets=$main/assets
game=$assets/paralellia
mkdir -p "$game" "$assets/licenses"
cp -R "$android_dir/res/." "$main/res/"
sed -i -e 's|@mipmap/ic_launcher_round"|@mipmap/paralellia"|g' -e 's|@mipmap/ic_launcher"|@mipmap/paralellia"|g' "$main/AndroidManifest.xml"
cp "$android_dir/app.gradle.kts" app/build.gradle.kts
cp "$android_dir/Paralellia.kt" "$main/java/online/fujinet/go/intv/"
# Match the printed attack digits and keep short taps visible to the ROM.
patch -d "$main/java/online/fujinet/go/intv" -p1 < "$android_dir/attack-keys.patch"
sed -i '/<application$/a\        android:name="online.fujinet.go.intv.Paralellia"' "$main/AndroidManifest.xml"
sed -i 's/>FujiNet Go Intv</>Paralellia</' "$main/res/values/strings.xml"
sed -i 's/setContentTitle("FujiNet Go Intv")/setContentTitle(getString(R.string.app_name))/' "$main/java/online/fujinet/go/intv/EmulatorSessionService.kt"

# Use the native libraries built for this exact upstream source release.
unzip -oq ../upstream.apk 'assets/fujinet/*' -d "$main"
unzip -oq ../upstream.apk 'lib/*/libintvcore.so' 'lib/*/libfujinet.so' -d ../native
mkdir -p "$main/jniLibs"
cp -r ../native/lib/. "$main/jniLibs/"
cp "$client"/intv-fujinet-controller.{bin,cfg} "$client"/bios/{miniexec,minigrom}.bin "$game"
cp -r "$client/bios/source" "$assets/licenses/mini-firmware-source"
cp "$client/bios/COPYING" "$assets/licenses/mini-firmware.txt"
cp "$client/source/LICENSE" "$assets/licenses/cartridge.txt"
cp LICENSE THIRD_PARTY_NOTICES.md "$assets/licenses/"
printf %s 'https://paralellia.73-114-44-177.sslip.io:443' > "$game/origin"

# Use the runner JDK rather than downloading the upstream developer's JDK.
rm -f gradle/gradle-daemon-jvm.properties
revision=$(git -C "$client" rev-parse HEAD)
version=${GAME_VERSION_CODE:-$(git -C "$client" rev-list --first-parent --count HEAD)}
bash gradlew --console=plain :app:assembleRelease "-PgameRevision=$revision" "-PgameVersionCode=$version"
apk=app/build/outputs/apk/release/app-release-unsigned.apk
for asset in intv-fujinet-controller.bin intv-fujinet-controller.cfg miniexec.bin minigrom.bin; do
    unzip -p "$apk" "assets/paralellia/$asset" | cmp - "$game/$asset"
done
cp "$apk" "$work/Paralellia-unsigned.apk"
