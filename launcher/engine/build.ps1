param([string] $Game="", [string] $Edits="")
$ErrorActionPreference="Stop"
$turned = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\turned')).Path
$temp = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\engine-temp'))
$env:GOROOT = Join-Path $turned 'go'
$go = Join-Path $env:GOROOT 'bin\go.exe'
$env:GOPATH = Join-Path $turned 'gopath'
$env:GOMODCACHE = Join-Path $env:GOPATH 'pkg\mod'
$env:GOCACHE = Join-Path $temp 'gocache'
$env:TEMP = $temp
$env:TMP = $temp
$env:GOTMPDIR = $temp
$env:LOCALAPPDATA = $temp
$env:APPDATA = $temp
$env:GOENV = 'off'
$env:GOWORK = 'off'
$env:GOPROXY = 'off'
$env:GOSUMDB = 'off'
$env:GOTOOLCHAIN = 'local'
$env:CGO_ENABLED = '0'
$env:GOFLAGS = '-mod=readonly -trimpath -buildvcs=false'
$env:GOARCH = 'amd64'
$env:GOOS = 'windows'
$null = New-Item -ItemType Directory -Force -Path $temp
$cache = Join-Path $turned 'gocache'
if (-not (Test-Path -LiteralPath $env:GOCACHE) -and (Test-Path -LiteralPath $cache)) {
    Copy-Item -LiteralPath $cache -Destination $env:GOCACHE -Recurse
}
$env:DUO_GAME=$Game
$env:DUO_EDITS=$Edits
$env:GOTELEMETRY='off'
Push-Location -LiteralPath $PSScriptRoot
try {
    & $go build -ldflags '-s -w' -o DuoEngine.exe .
    if ($LASTEXITCODE -ne 0) {throw 'Build failed.'}
    & $go test -count=1 -v .
    if ($LASTEXITCODE -ne 0) {throw 'Tests failed.'}
    Get-FileHash -LiteralPath 'DuoEngine.exe' | Format-List Hash,Path
} finally {
    Pop-Location
}
