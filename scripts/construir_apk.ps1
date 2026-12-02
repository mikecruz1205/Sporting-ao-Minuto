# Constrói e assina a APK Android (TWA) do Sporting ao Minuto.
#
# Antes de uma versão nova, sobe a versão em DOIS sítios (o Android só instala
# por cima se o versionCode for maior):
#   android/twa-manifest.json   appVersionCode / appVersionName
#   android/app/build.gradle    versionCode / versionName
# e em js/data.js (CONFIG.app.apk.versao).
#
# Ferramentas (instaladas em 2026-12-02, fora do repositório):
#   ~/.bubblewrap/jdk-17.0.21.1+2      Java 17 (Eclipse Adoptium)
#   ~/.bubblewrap/android_sdk          SDK Android (platform 36, build-tools 36.1.0)
#   ~/.sporting-ao-minuto/android.keystore   a chave de assinatura (alias "android").
#     Guarda uma cópia de segurança: sem ela, as próximas versões não instalam
#     por cima da atual (é preciso desinstalar primeiro).
#
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\construir_apk.ps1

$ErrorActionPreference = 'Stop'
$casa  = $env:USERPROFILE
$raiz  = Split-Path -Parent $PSScriptRoot
$proj  = Join-Path $raiz 'android'
$env:JAVA_HOME = Join-Path $casa '.bubblewrap\jdk-17.0.21.1+2'
$env:ANDROID_HOME = Join-Path $casa '.bubblewrap\android_sdk'
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:Path = (Join-Path $env:JAVA_HOME 'bin') + ';' + $env:Path
$bt    = Join-Path $env:ANDROID_HOME 'build-tools\36.1.0'
$chave = Join-Path $casa '.sporting-ao-minuto\android.keystore'
if (-not (Test-Path $chave)) { throw "Falta a chave de assinatura em $chave" }

# o Windows deste PC não procura programas na pasta atual: caminho explícito
Push-Location $proj
try { & .\gradlew.bat assembleRelease --no-daemon -q; if ($LASTEXITCODE) { throw 'o Gradle falhou' } }
finally { Pop-Location }

$semAssinatura = Join-Path $proj 'app\build\outputs\apk\release\app-release-unsigned.apk'
$alinhada = Join-Path $proj 'app-release-aligned.apk'
$final = Join-Path $proj 'sporting-ao-minuto.apk'
& (Join-Path $bt 'zipalign.exe') -f -p 4 $semAssinatura $alinhada
# "android" é a palavra-passe padrão do Android, não um segredo: o que protege
# a chave é o ficheiro só existir neste PC.
& (Join-Path $bt 'apksigner.bat') sign --ks $chave --ks-key-alias android --ks-pass pass:android --key-pass pass:android --out $final $alinhada
& (Join-Path $bt 'apksigner.bat') verify --print-certs $final | Select-String 'SHA-256'

New-Item -ItemType Directory -Force (Join-Path $raiz 'app') | Out-Null
Copy-Item $final (Join-Path $raiz 'app\sporting-ao-minuto.apk') -Force
Write-Host "Pronta: app\sporting-ao-minuto.apk ($([math]::Round((Get-Item $final).Length / 1MB, 1)) MB). Faz commit e push para a publicar no site."
