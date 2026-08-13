[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ExternalWorkRoot,
    [Parameter(Mandatory = $true)]
    [string]$ReleaseIdentityPath,
    [Parameter(Mandatory = $true)]
    [string]$EvidenceRoot,
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-fA-F]{40}$')]
    [string]$SourceCommit,
    [string]$PythonDownloadUrl = 'https://www.python.org/ftp/python/3.13.2/python-3.13.2-embed-amd64.zip',
    [string]$PythonExecutable = 'python',
    [string]$InnoSetupCompiler,
    [switch]$SkipDownloads,
    [switch]$SkipInstaller,
    [switch]$ValidateProjectOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$RequiredProjectPaths = @(
    'pyproject.toml',
    'uv.lock',
    'src\researchtrace',
    'packaging\windows\release_identity.py',
    'scripts\canonical_git_source.py'
)
foreach ($RelativePath in $RequiredProjectPaths) {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $RelativePath))) {
        throw "ResearchTrace project identity check failed: missing $RelativePath"
    }
}

$ReleaseIdentityPath = [IO.Path]::GetFullPath($ReleaseIdentityPath)
$EvidenceRoot = [IO.Path]::GetFullPath($EvidenceRoot)
if (-not (Test-Path -LiteralPath $ReleaseIdentityPath -PathType Leaf)) { throw "ReleaseIdentityPath is missing" }
$ReleaseIdentity = Get-Content -LiteralPath $ReleaseIdentityPath -Raw | ConvertFrom-Json
$WheelFilename = [string]$ReleaseIdentity.wheel_filename
if ([IO.Path]::GetFileName($WheelFilename) -ne $WheelFilename -or -not $WheelFilename.EndsWith('.whl', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'release identity wheel_filename is unsafe'
}
$WheelPath = Join-Path (Join-Path $ProjectRoot 'dist') $WheelFilename
& $PythonExecutable (Join-Path $PSScriptRoot 'release_identity.py') --identity $ReleaseIdentityPath --wheel $WheelPath --pyproject (Join-Path $ProjectRoot 'pyproject.toml') --source-commit $SourceCommit
if ($LASTEXITCODE -ne 0) { throw "release identity validation failed with exit code $LASTEXITCODE" }
$WheelHash = $ReleaseIdentity.wheel_sha256
if ($ValidateProjectOnly) {
    [ordered]@{ project_root = $ProjectRoot; project_identity = $true; wheel_sha256 = $WheelHash } | ConvertTo-Json -Compress
    return
}

$ExternalWorkRoot = [IO.Path]::GetFullPath($ExternalWorkRoot)
$ProjectPrefix = $ProjectRoot.TrimEnd('\') + '\'
if ($ExternalWorkRoot.Equals($ProjectRoot, [StringComparison]::OrdinalIgnoreCase) -or $ExternalWorkRoot.StartsWith($ProjectPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'ExternalWorkRoot must be outside the project directory'
}
$DownloadRoot = Join-Path $ExternalWorkRoot 'downloads'
$Wheelhouse = Join-Path $ExternalWorkRoot 'wheelhouse'
$WheelhouseLockManifest = Join-Path $ExternalWorkRoot 'locked-wheelhouse-manifest.json'
$CanonicalSourceRoot = Join-Path $ExternalWorkRoot 'canonical-source'
$CanonicalSourceManifest = Join-Path $EvidenceRoot 'canonical-source-manifest.json'
$PythonZip = Join-Path $DownloadRoot 'python-3.13.2-embed-amd64.zip'
$RuntimeRoot = Join-Path $ProjectRoot 'dist\windows\runtime'
$ProtectedFreeze = [IO.Path]::GetFullPath((Join-Path $ProjectRoot '.test-results\freeze'))
$GitMetadata = [IO.Path]::GetFullPath((Join-Path $ProjectRoot '.git'))
if ($EvidenceRoot.Equals($ProtectedFreeze, [StringComparison]::OrdinalIgnoreCase) -or $EvidenceRoot.StartsWith($ProtectedFreeze.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'EvidenceRoot cannot be the historical freeze directory'
}
if ($EvidenceRoot.Equals($ProjectRoot, [StringComparison]::OrdinalIgnoreCase) -or $EvidenceRoot.Equals($GitMetadata, [StringComparison]::OrdinalIgnoreCase) -or $EvidenceRoot.StartsWith($GitMetadata.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'EvidenceRoot cannot be the project root or Git metadata'
}
$TrackedSourceRoots = @('packaging', 'src', 'tests', 'scripts') | ForEach-Object { [IO.Path]::GetFullPath((Join-Path $ProjectRoot $_)) }
foreach ($TrackedSourceRoot in $TrackedSourceRoots) {
    if ($EvidenceRoot.Equals($TrackedSourceRoot, [StringComparison]::OrdinalIgnoreCase) -or $EvidenceRoot.StartsWith($TrackedSourceRoot.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'EvidenceRoot cannot be inside tracked source'
    }
}
$ProvenancePath = Join-Path $EvidenceRoot 'windows-runtime-wheel-provenance.json'
$RecordIntegrityPath = Join-Path $EvidenceRoot 'windows-runtime-record-integrity.json'
$RecordDetailsPath = Join-Path $EvidenceRoot 'windows-runtime-record-details.json'
$SanitizerScopePath = Join-Path $EvidenceRoot 'windows-runtime-sanitizer-scope.json'
New-Item -ItemType Directory -Force -Path $DownloadRoot, $Wheelhouse, $RuntimeRoot, $EvidenceRoot | Out-Null
& $PythonExecutable (Join-Path $ProjectRoot 'scripts\canonical_git_source.py') --repo $ProjectRoot --source-commit $SourceCommit --output-root $CanonicalSourceRoot --manifest $CanonicalSourceManifest --require-formal-state
if ($LASTEXITCODE -ne 0) { throw "canonical Git source export failed with exit code $LASTEXITCODE" }

if (-not $SkipDownloads) {
    if (Test-Path -LiteralPath $Wheelhouse) {
        Get-ChildItem -LiteralPath $Wheelhouse -Force | Remove-Item -Recurse -Force
    }
    $ExpectedPythonZipHash = '1e803610b140cbf69dfa2ceaaeb39651bef75a239c381289e827c30862a27b93'
    $ExpectedPythonZipSize = 10854852
    $PythonZipValid = (Test-Path -LiteralPath $PythonZip -PathType Leaf)
    if ($PythonZipValid) {
        $PythonZipValid = (Get-Item -LiteralPath $PythonZip).Length -eq $ExpectedPythonZipSize -and
            (Get-FileHash -LiteralPath $PythonZip -Algorithm SHA256).Hash.ToLowerInvariant() -eq $ExpectedPythonZipHash
    }
    if (-not $PythonZipValid) {
        Invoke-WebRequest -Uri $PythonDownloadUrl -OutFile $PythonZip -MaximumRedirection 0
    }
    if ((Get-Item -LiteralPath $PythonZip).Length -ne $ExpectedPythonZipSize -or
        (Get-FileHash -LiteralPath $PythonZip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedPythonZipHash) {
        throw 'official CPython embeddable ZIP hash or size mismatch'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $PythonArchive = [IO.Compression.ZipFile]::OpenRead($PythonZip)
    try {
        $PythonMembers = @($PythonArchive.Entries | Select-Object -ExpandProperty FullName)
        foreach ($RequiredPythonMember in @('python.exe', 'pythonw.exe', 'python313.dll', 'python313.zip', 'python313._pth')) {
            if ($RequiredPythonMember -notin $PythonMembers) {
                throw "official CPython embeddable ZIP missing $RequiredPythonMember"
            }
        }
    }
    finally {
        $PythonArchive.Dispose()
    }
    # Network policy: ignore inherited proxy/index overrides and use only the
    # user-authorized official PyPI endpoint for this process.
    $env:HTTP_PROXY = $null
    $env:HTTPS_PROXY = $null
    $env:ALL_PROXY = $null
    $env:http_proxy = $null
    $env:https_proxy = $null
    $env:all_proxy = $null
    $env:PIP_PROXY = $null
    $env:PIP_INDEX_URL = $null
    $env:PIP_EXTRA_INDEX_URL = $null
    $PlanJson = & $PythonExecutable (Join-Path $PSScriptRoot 'download_locked_wheelhouse.py') --lock (Join-Path $ProjectRoot 'uv.lock') --wheel $WheelPath --wheelhouse $Wheelhouse --plan-only
    if ($LASTEXITCODE -ne 0) { throw "locked wheelhouse plan failed with exit code $LASTEXITCODE" }
    # Windows PowerShell 5.1 preserves a top-level JSON array as one nested
    # Object[] pipeline item.  Copy it explicitly so foreach receives one
    # locked-Wheel object at a time on both Windows PowerShell and pwsh.
    $ParsedDownloadPlan = $PlanJson | ConvertFrom-Json
    $DownloadPlan = @()
    foreach ($PlanItem in $ParsedDownloadPlan) {
        $DownloadPlan += $PlanItem
    }
    foreach ($LockedWheel in $DownloadPlan) {
        $Target = Join-Path $Wheelhouse $LockedWheel.filename
        $NeedsDownload = -not (Test-Path -LiteralPath $Target -PathType Leaf)
        if (-not $NeedsDownload) {
            $NeedsDownload = (Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $LockedWheel.sha256
        }
        if ($NeedsDownload) {
            Invoke-WebRequest -Uri $LockedWheel.url -OutFile $Target -MaximumRedirection 0
        }
        $ActualHash = (Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($ActualHash -ne $LockedWheel.sha256 -or (Get-Item -LiteralPath $Target).Length -ne $LockedWheel.size) {
            throw "locked Wheel hash or size mismatch after download: $($LockedWheel.filename)"
        }
    }
    Copy-Item -LiteralPath $WheelPath -Destination (Join-Path $Wheelhouse (Split-Path $WheelPath -Leaf)) -Force
    & $PythonExecutable (Join-Path $PSScriptRoot 'download_locked_wheelhouse.py') --lock (Join-Path $ProjectRoot 'uv.lock') --wheel $WheelPath --wheelhouse $Wheelhouse --manifest $WheelhouseLockManifest --offline
    if ($LASTEXITCODE -ne 0) { throw "locked wheelhouse verification failed with exit code $LASTEXITCODE" }
} elseif (-not (Test-Path -LiteralPath $PythonZip -PathType Leaf)) {
    throw "SkipDownloads requires $PythonZip"
} elseif (-not (Test-Path -LiteralPath $WheelhouseLockManifest -PathType Leaf)) {
    throw "SkipDownloads requires $WheelhouseLockManifest"
}

$LockedManifest = Get-Content -LiteralPath $WheelhouseLockManifest -Raw | ConvertFrom-Json
foreach ($LockedPackage in $LockedManifest.packages) {
    $LockedFile = Join-Path $Wheelhouse $LockedPackage.filename
    if (-not (Test-Path -LiteralPath $LockedFile -PathType Leaf)) { throw "locked wheel is missing: $($LockedPackage.filename)" }
    $ActualLockedHash = (Get-FileHash -LiteralPath $LockedFile -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualLockedHash -ne $LockedPackage.sha256) { throw "locked wheel hash mismatch: $($LockedPackage.filename)" }
}

$NonWheels = @(Get-ChildItem -LiteralPath $Wheelhouse -File | Where-Object { $_.Extension -ne '.whl' })
if ($NonWheels.Count -ne 0) { throw "wheelhouse contains non-Wheel files: $($NonWheels.Name -join ', ')" }

if (Test-Path -LiteralPath $RuntimeRoot) {
    Get-ChildItem -LiteralPath $RuntimeRoot -Force | Remove-Item -Recurse -Force
}
Expand-Archive -LiteralPath $PythonZip -DestinationPath $RuntimeRoot -Force
New-Item -ItemType Directory -Force -Path (Join-Path $RuntimeRoot 'Lib\site-packages'), (Join-Path $RuntimeRoot 'launcher') | Out-Null

$PthPath = Join-Path $RuntimeRoot 'python313._pth'
@(
    'python313.zip'
    '.'
    'Lib'
    'Lib\site-packages'
    'launcher'
    'import site'
) | Set-Content -LiteralPath $PthPath -Encoding ASCII

$LockedWheelPaths = @(Get-ChildItem -LiteralPath $Wheelhouse -Filter '*.whl' -File | Sort-Object Name | Select-Object -ExpandProperty FullName)
if ($LockedWheelPaths.Count -eq 0) { throw 'wheelhouse is empty' }
& $PythonExecutable (Join-Path $PSScriptRoot 'assemble_locked_runtime.py') --manifest $WheelhouseLockManifest --wheelhouse $Wheelhouse --site-packages (Join-Path $RuntimeRoot 'Lib\site-packages') --output $ProvenancePath --release-identity $ReleaseIdentityPath --formal-wheel $WheelPath --pyproject (Join-Path $ProjectRoot 'pyproject.toml') --source-commit $SourceCommit
if ($LASTEXITCODE -ne 0) { throw "deterministic locked Wheel assembly failed with exit code $LASTEXITCODE" }
Copy-Item -LiteralPath $ProvenancePath -Destination (Join-Path $ProjectRoot 'dist\windows\windows-runtime-wheel-provenance.json') -Force

Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'launcher_support.py') -Destination (Join-Path $RuntimeRoot 'launcher\launcher_support.py') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'researchtrace_launcher.pyw') -Destination (Join-Path $RuntimeRoot 'launcher\researchtrace_launcher.pyw') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'researchtrace_stop.pyw') -Destination (Join-Path $RuntimeRoot 'launcher\researchtrace_stop.pyw') -Force

$RuntimePython = Join-Path $RuntimeRoot 'python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $RuntimePython -B -I -c "import json,pathlib,researchtrace,sys; print(json.dumps({'python':sys.version,'executable':str(pathlib.Path(sys.executable).resolve()),'package':str(pathlib.Path(researchtrace.__file__).resolve()),'version':researchtrace.__version__}))"
if ($LASTEXITCODE -ne 0) { throw "embedded runtime import failed with exit code $LASTEXITCODE" }

& $PythonExecutable (Join-Path $PSScriptRoot 'sanitize_runtime_metadata.py') $RuntimeRoot --provenance $ProvenancePath --output $SanitizerScopePath
if ($LASTEXITCODE -ne 0) { throw "runtime metadata sanitization failed with exit code $LASTEXITCODE" }
& $RuntimePython -B -I -c "import json,pathlib,pydantic_core,researchtrace,sys,watchfiles; print(json.dumps({'post_sanitize_import':True,'executable':str(pathlib.Path(sys.executable).resolve()),'version':researchtrace.__version__}))"
if ($LASTEXITCODE -ne 0) { throw "post-sanitization embedded runtime import failed with exit code $LASTEXITCODE" }

& $PythonExecutable (Join-Path $PSScriptRoot 'verify_runtime_records.py') --site-packages (Join-Path $RuntimeRoot 'Lib\site-packages') --output $RecordIntegrityPath --details-output $RecordDetailsPath
if ($LASTEXITCODE -ne 0) { throw "runtime RECORD integrity verification failed with exit code $LASTEXITCODE" }

$LockConsistencyPath = Join-Path $EvidenceRoot 'windows-lock-runtime-consistency.json'
& $PythonExecutable (Join-Path $PSScriptRoot 'verify_locked_runtime.py') --manifest $WheelhouseLockManifest --site-packages (Join-Path $RuntimeRoot 'Lib\site-packages') --output $LockConsistencyPath
if ($LASTEXITCODE -ne 0) { throw "runtime does not match uv.lock; verifier exit code $LASTEXITCODE" }

$WheelhouseRows = @(
    Get-ChildItem -LiteralPath $Wheelhouse -File | Sort-Object Name | ForEach-Object {
        $Domain = if ($_.Name -ieq $ReleaseIdentity.wheel_filename) { 'local-audited-wheel' } else { 'files.pythonhosted.org' }
        [ordered]@{ file = $_.Name; size = $_.Length; sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant(); download_domain = $Domain }
    }
)
$WheelhouseManifest = [ordered]@{ schema_version = 1; all_binary_wheels = $true; sdist_count = 0; count = $WheelhouseRows.Count; files = $WheelhouseRows }
$WheelhouseManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'windows-wheelhouse-manifest.json') -Encoding UTF8
$WheelhouseManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'windows-wheelhouse-hashes.json') -Encoding UTF8

$RuntimeRows = @(
    Get-ChildItem -LiteralPath $RuntimeRoot -Recurse -File | Sort-Object FullName | ForEach-Object {
        [ordered]@{ path = $_.FullName.Substring($RuntimeRoot.Length + 1).Replace('\','/'); size = $_.Length; sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
    }
)
$RuntimeTotalSize = (Get-ChildItem -LiteralPath $RuntimeRoot -Recurse -File | Measure-Object Length -Sum).Sum
$RuntimeManifest = [ordered]@{ schema_version = 1; python_version = '3.13.2'; architecture = 'amd64'; wheel_sha256 = $WheelHash; file_count = $RuntimeRows.Count; total_size = $RuntimeTotalSize; files = $RuntimeRows }
$RuntimeManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $RuntimeRoot 'manifest.json') -Encoding UTF8
$RuntimeManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'windows-runtime-layout.json') -Encoding UTF8
$RuntimeManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'windows-installer-runtime-input-manifest.json') -Encoding UTF8

$DownloadEvidence = [ordered]@{ source = $PythonDownloadUrl; version = '3.13.2'; architecture = 'amd64'; file = 'python-3.13.2-embed-amd64.zip'; size = (Get-Item -LiteralPath $PythonZip).Length; sha256 = (Get-FileHash -LiteralPath $PythonZip -Algorithm SHA256).Hash.ToLowerInvariant() }
$DownloadEvidence | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'python-embed-download.json') -Encoding UTF8
$DownloadEvidence | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $EvidenceRoot 'python-runtime-hash.json') -Encoding UTF8

if (-not $SkipInstaller) {
    if (-not $InnoSetupCompiler) { throw 'InnoSetupCompiler is required unless SkipInstaller is used' }
    & $InnoSetupCompiler (Join-Path $PSScriptRoot 'researchtrace.iss')
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }
}

$FinalWheelHash = (Get-FileHash -LiteralPath $WheelPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($FinalWheelHash -ne $ReleaseIdentity.wheel_sha256) { throw "Wheel changed during build: $FinalWheelHash" }
