# Build JoinKeeperAccessibilityCompanion APK with aapt2 + javac + d8 + apksigner
$ErrorActionPreference = "Stop"

$Sdk      = "$env:LOCALAPPDATA\Android\Sdk"
$Bt       = Join-Path $Sdk "build-tools\36.0.0"
$Jdk      = "C:\Program Files\Android\Android Studio\jbr"
$Jar      = Join-Path $Sdk "platforms\android-34\android.jar"
$Src      = "C:\Users\jonas\AppData\Local\Temp\opencode\jkcompanion\JoinKeeperAccessibilityCompanion"
$Work     = "C:\Users\jonas\AppData\Local\Temp\opencode\jkbuild"
$Out      = "C:\Users\jonas\Downloads\JoinKeeperSwitchAssistant.apk"

foreach ($p in @($Bt, $Jdk, $Jar, $Src)) {
    if (-not (Test-Path -LiteralPath $p)) { throw "missing: $p" }
}

if (Test-Path -LiteralPath $Work) { Remove-Item -LiteralPath $Work -Recurse -Force }
New-Item -ItemType Directory -Path $Work | Out-Null
foreach ($d in @("compiled", "gen", "classes", "dex")) {
    New-Item -ItemType Directory -Path (Join-Path $Work $d) | Out-Null
}

$env:JAVA_HOME = $Jdk
$env:PATH = "$Jdk\bin;$Bt;$env:PATH"

$manifest = Join-Path $Work "AndroidManifest.xml"
$rawManifest = Get-Content -LiteralPath (Join-Path $Src "app\src\main\AndroidManifest.xml") -Raw
# Gradle supplies the namespace; aapt2 needs it on the manifest.
$rawManifest = $rawManifest -replace '<manifest xmlns:android="http://schemas.android.com/apk/res/android">',
    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.scriptbot.switchassistant">'
Set-Content -LiteralPath $manifest -Value $rawManifest -Encoding UTF8

Write-Host "== compile resources =="
& (Join-Path $Bt "aapt2.exe") compile --dir (Join-Path $Src "app\src\main\res") -o (Join-Path $Work "compiled\res.zip")
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed" }

Write-Host "== link resources =="
& (Join-Path $Bt "aapt2.exe") link `
    -o (Join-Path $Work "base.apk") `
    -I $Jar `
    --manifest $manifest `
    -R (Join-Path $Work "compiled\res.zip") `
    --java (Join-Path $Work "gen") `
    --min-sdk-version 26 `
    --target-sdk-version 32 `
    --version-code 1 `
    --version-name "0.1-preview" `
    --auto-add-overlay
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed" }

Write-Host "== compile java =="
$sources = Get-ChildItem -Path (Join-Path $Src "app\src\main\java") -Recurse -Filter *.java | ForEach-Object { $_.FullName }
$genSources = Get-ChildItem -Path (Join-Path $Work "gen") -Recurse -Filter *.java | ForEach-Object { $_.FullName }
& (Join-Path $Jdk "bin\javac.exe") `
    -nowarn -source 8 -target 8 `
    -classpath $Jar `
    -d (Join-Path $Work "classes") `
    @($sources + $genSources)
if ($LASTEXITCODE -ne 0) { throw "javac failed" }

Write-Host "== dex =="
$classFiles = Get-ChildItem -Path (Join-Path $Work "classes") -Recurse -Filter *.class | ForEach-Object { $_.FullName }
& (Join-Path $Bt "d8.bat") --lib $Jar --min-api 26 --output (Join-Path $Work "dex") @classFiles
if ($LASTEXITCODE -ne 0) { throw "d8 failed" }

Write-Host "== package =="
py -c "import zipfile,sys; apk=sys.argv[1]; dex=sys.argv[2]; z=zipfile.ZipFile(apk,'a',zipfile.ZIP_DEFLATED); z.write(dex,'classes.dex'); z.close(); print('dex added')" (Join-Path $Work "base.apk") (Join-Path $Work "dex\classes.dex")
if ($LASTEXITCODE -ne 0) { throw "dex packaging failed" }

Write-Host "== align =="
& (Join-Path $Bt "zipalign.exe") -f -p 4 (Join-Path $Work "base.apk") (Join-Path $Work "aligned.apk")
if ($LASTEXITCODE -ne 0) { throw "zipalign failed" }

Write-Host "== keystore =="
$ks = Join-Path $Work "debug.keystore"
& (Join-Path $Jdk "bin\keytool.exe") -genkeypair -v `
    -keystore $ks -storepass android -keypass android `
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 `
    -dname "CN=Android Debug,O=Android,C=US"
if ($LASTEXITCODE -ne 0) { throw "keytool failed" }

Write-Host "== sign =="
& (Join-Path $Bt "apksigner.bat") sign `
    --ks $ks --ks-pass pass:android --key-pass pass:android `
    --ks-key-alias androiddebugkey `
    --min-sdk-version 26 `
    --out $Out `
    (Join-Path $Work "aligned.apk")
if ($LASTEXITCODE -ne 0) { throw "apksigner failed" }

Write-Host "== verify =="
& (Join-Path $Bt "apksigner.bat") verify --verbose $Out
& (Join-Path $Bt "aapt2.exe") dump badging $Out | Select-Object -First 6
Get-Item -LiteralPath $Out | Select-Object FullName, Length
