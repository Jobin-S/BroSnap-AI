. (Join-Path $PSScriptRoot "common.ps1")
$forbidden = '^(data|models|release|build|\.venv)/|(^|/)(dist|target|node_modules|logs|exports?)/|\.(db|onnx|exe|msi|npy|log)$'
$tracked = git -C $RepoRoot ls-files | Where-Object { $_ -match $forbidden }
if ($tracked) { throw "Forbidden generated/runtime files are tracked:`n$($tracked -join "`n")" }
Write-Host "Repository safety check passed."
