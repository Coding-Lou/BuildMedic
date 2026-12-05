#!/usr/bin/env bash
# Usage: ci/build.sh <build|test|package|clean> [runtime]
set -euo pipefail
cd "$(dirname "$0")/.."

target="${1:?usage: build.sh <build|test|package|clean> [runtime]}"
runtime="${2:-linux-x64}"
solution=BuildFarm.slnx
app=src/BuildFarm.App

case "$target" in
    build)
        dotnet build "$solution" --configuration Release --nologo
        ;;
    test)
        rm -rf artifacts/test-results
        dotnet test "$solution" --configuration Release --no-build --nologo \
            --logger "junit;LogFilePath=$PWD/artifacts/test-results/{assembly}.xml"
        ;;
    package)
        out="artifacts/publish/$runtime"
        zipfile="$PWD/artifacts/buildfarm-$runtime-cl${BUILD_CHANGE:-local}.zip"
        rm -rf "$out" artifacts/buildfarm-"$runtime"-*.zip
        dotnet publish "$app" --configuration Release --runtime "$runtime" \
            --self-contained false --output "$out" --nologo
        (cd "$out" && zip -qr "$zipfile" .)
        echo "Packaged $zipfile"
        ;;
    clean)
        find . -type d \( -name bin -o -name obj \) -prune -exec rm -rf {} +
        rm -rf artifacts
        ;;
    *)
        echo "unknown target: $target" >&2
        exit 2
        ;;
esac
