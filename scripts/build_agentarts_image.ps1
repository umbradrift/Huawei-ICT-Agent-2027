<#
.SYNOPSIS
  Package, build (SWR-compatible), and optionally push the AgentArts planner Docker image.
.EXAMPLE
  .\scripts\build_agentarts_image.ps1 -SwrOrg my-org -Tag v1.0.0 -Arch amd64 -Push
#>
param(
    [Parameter(Mandatory = $true)][string]$SwrOrg,
    [string]$Tag = "v1.0.0",
    [ValidateSet("amd64", "arm64")][string]$Arch = "amd64",
    [string]$Region = $(if ($env:AGENTARTS_REGION) { $env:AGENTARTS_REGION } else { "cn-southwest-2" }),
    [switch]$Push
)

$ErrorActionPreference = "Stop"
$Image = "swr.$Region.myhuaweicloud.com/$SwrOrg/ict-agent-planner:$Tag"
$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("agentarts-build-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TmpDir | Out-Null

try {
    $ZipPath = Join-Path $TmpDir "planner.zip"
    $BuildDir = Join-Path $TmpDir "ctx"
    New-Item -ItemType Directory -Path $BuildDir | Out-Null

    Write-Host "[1/3] Packaging allowlisted planner source archive..."
    $Sha = python scripts/package_planner.py $ZipPath
    if ($LASTEXITCODE -ne 0) { throw "package_planner.py failed" }
    Write-Host "      planner.zip SHA-256: $Sha"

    Expand-Archive -Path $ZipPath -DestinationPath $BuildDir

    Write-Host "[2/3] Building Docker image ($Image, linux/$Arch) with SWR-compatible media types..."
    $env:DOCKER_BUILDKIT = "0"
    $env:BUILDKIT_USE_OCI_MEDIA_TYPES = "0"
    docker build --platform "linux/$Arch" -t $Image $BuildDir
    if ($LASTEXITCODE -ne 0) { throw "docker build failed" }

    if ($Push) {
        Write-Host "[3/3] Pushing image to Huawei Cloud SWR..."
        docker push $Image
        if ($LASTEXITCODE -ne 0) { throw "docker push failed" }
        Write-Host "Done. Use image URL in AgentArts Runtime console: $Image"
    } else {
        Write-Host "[3/3] Build complete (not pushed). Login to SWR then run:"
        Write-Host "      docker push $Image"
    }
} finally {
    Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue
}
