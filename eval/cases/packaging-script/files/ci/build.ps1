#!/usr/bin/env pwsh
# Usage: ci/build.ps1 -Target <build|test|package|clean> [-Runtime win-x64]
param(
    [Parameter(Mandatory)]
    [ValidateSet('build', 'test', 'package', 'clean')]
    [string] $Target,

    [string] $Runtime = 'win-x64'
)

$ErrorActionPreference = 'Stop'
# Without this, a failing "dotnet" call would NOT stop the script.
$PSNativeCommandUseErrorActionPreference = $true

Set-Location (Join-Path $PSScriptRoot '..')
$solution = 'BuildFarm.slnx'
$app = 'src/BuildFarm.Game'

switch ($Target) {
    'build' {
        dotnet build $solution --configuration Release --nologo
    }
    'test' {
        Remove-Item artifacts/test-results -Recurse -Force -ErrorAction SilentlyContinue
        dotnet test $solution --configuration Release --no-build --nologo `
            --logger "junit;LogFilePath=$PWD/artifacts/test-results/{assembly}.xml"
    }
    'package' {
        $change = if ($env:BUILD_CHANGE) { $env:BUILD_CHANGE } else { 'local' }
        $out = "artifacts/publish/$Runtime"
        $zip = "artifacts/buildfarm-$Runtime-cl$change.zip"
        Remove-Item $out, "artifacts/buildfarm-$Runtime-*.zip" -Recurse -Force -ErrorAction SilentlyContinue
        dotnet publish $app --configuration Release --runtime $Runtime `
            --self-contained false --output $out --nologo
        Compress-Archive -Path "$out/*" -DestinationPath $zip
        Write-Host "Packaged $zip"
    }
    'clean' {
        Get-ChildItem -Recurse -Directory -Include bin, obj | Remove-Item -Recurse -Force
        Remove-Item artifacts -Recurse -Force -ErrorAction SilentlyContinue
    }
}
