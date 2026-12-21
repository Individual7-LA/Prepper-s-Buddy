#!/bin/bash
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
OUT=$HERE/out
KEY=${KEYSTORE:?set KEYSTORE to your signing key}
rm -rf $OUT && mkdir -p $OUT/gen $OUT/classes $OUT/apk/lib/arm64-v8a
aapt package -f -m -J $OUT/gen -M $HERE/AndroidManifest.xml -S $HERE/res -A $HERE/assets -I $JAR -F $OUT/base.apk
javac -nowarn -Xlint:-options --release 8 -cp $JAR -d $OUT/classes $OUT/gen/app/preppersbuddy/R.java $HERE/src/app/preppersbuddy/*.java
dalvik-exchange --dex --min-sdk-version=24 --output=$OUT/apk/classes.dex $OUT/classes
cp $HERE/libs/libbrain-fast.so $HERE/libs/libbrain-basic.so $OUT/apk/lib/arm64-v8a/
cp $OUT/base.apk $OUT/unsigned.apk
(cd $OUT/apk && zip -q -r $OUT/unsigned.apk classes.dex lib)
zipalign -f -p 4 $OUT/unsigned.apk $OUT/aligned.apk
apksigner sign --ks $KEY --ks-pass env:KEYPASS --out $OUT/PreppersBuddy-Android.apk $OUT/aligned.apk
apksigner verify --print-certs $OUT/PreppersBuddy-Android.apk | head -2
