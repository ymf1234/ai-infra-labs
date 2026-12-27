"""Build a standalone Android project from the checked host export."""
import argparse, hashlib, json, shutil
from pathlib import Path
from assistant46 import ROOT, WORDS, KEYS, EVENT, CASES
def generate(model, dest):
    digest=hashlib.sha256(model.read_bytes()).hexdigest()
    dest.mkdir(parents=True,exist_ok=False)
    def put(name,s):
        p=dest/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(s,encoding="utf-8")
    put("settings.gradle", """pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = 'Lake46'
include ':app'
""")
    put("gradle.properties","android.useAndroidX=true\n")
    put("app/build.gradle","""plugins { id 'com.android.application' version '8.7.3' }
android {
    namespace 'course.lake46'
    compileSdk 35
    defaultConfig {
        applicationId 'course.lake46'
        minSdk 29
        targetSdk 34
        versionCode 1
        versionName "1.0"
        ndk { abiFilters 'arm64-v8a', 'x86_64' }
    }
    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}
dependencies { implementation 'org.pytorch:executorch-android:1.0.0' }
""")
    put("app/src/main/AndroidManifest.xml", """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <application android:allowBackup="false" android:label="湖畔夜跑 · 练习">
    <activity android:name=".MainActivity" android:exported="true">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
  </application>
</manifest>
""")
    base="app/src/main/assets/"
    spec=dict(words=WORDS,keys=KEYS,event=EVENT,cases=CASES,sha256=digest)
    put(base+"card.json",json.dumps(spec,ensure_ascii=False))
    shutil.copyfile(model,dest/base/"lake.pte")
    put("app/src/main/java/course/lake46/MainActivity.java",(ROOT/"MainActivity.java").read_text(encoding="utf-8"))
    return digest
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("model",type=Path)
    p.add_argument("dest",type=Path)
    args=p.parse_args()
    print("PTE SHA-256",generate(args.model,args.dest))
