
# ============================================================
# transfer_in_batches.ps1
# Copies all files from csvxcvsc -> stressdetection12 in ~50MB
# batches, committing and pushing after each batch.
# ============================================================

$sourceRoot  = "c:\Users\Lenovo\Desktop\stress-detection-1234\csvxcvsc"
$destRoot    = "c:\Users\Lenovo\Desktop\stress-detection-1234\stressdetection12"
$batchSizeMB = 50
$batchSizeB  = $batchSizeMB * 1MB

# Folders/patterns to SKIP (not copy to GitHub)
$skipPatterns = @('\.git', 'node_modules', '\.venv')

# ---- Collect all files ----
Write-Host "`n=== Collecting file list from source ===" -ForegroundColor Cyan
$allFiles = Get-ChildItem -Path $sourceRoot -Recurse -File | Where-Object {
    $path = $_.FullName
    $skip = $false
    foreach ($pattern in $skipPatterns) {
        if ($path -match $pattern) { $skip = $true; break }
    }
    -not $skip
} | Sort-Object Length   # smallest first so we pack more files per batch

Write-Host "Total files to transfer: $($allFiles.Count)"
$totalBytes = ($allFiles | Measure-Object -Property Length -Sum).Sum
Write-Host "Total data: $([math]::Round($totalBytes/1GB,3)) GB ($([math]::Round($totalBytes/1MB,1)) MB)"

# ---- State tracking ----
$progressFile = Join-Path $destRoot "transfer_progress.txt"
$doneFiles = @{}
if (Test-Path $progressFile) {
    Write-Host "`nResuming from previous run — loading progress..." -ForegroundColor Yellow
    Get-Content $progressFile | ForEach-Object { $doneFiles[$_] = $true }
    Write-Host "$($doneFiles.Count) files already transferred."
}

# Filter out already-done files
$remaining = $allFiles | Where-Object { -not $doneFiles.ContainsKey($_.FullName) }
Write-Host "Files remaining: $($remaining.Count)"

if ($remaining.Count -eq 0) {
    Write-Host "`nAll files already transferred! Nothing to do." -ForegroundColor Green
    exit 0
}

# ---- Batch loop ----
$batchNum       = 0
$batchBytes     = 0
$batchFileList  = @()
$totalTransferred = ($doneFiles.Count)

Set-Location $destRoot

foreach ($file in $remaining) {
    # Compute destination path (preserve relative structure)
    $relativePath = $file.FullName.Substring($sourceRoot.Length).TrimStart('\')
    $destPath     = Join-Path $destRoot $relativePath
    $destDir      = Split-Path $destPath -Parent

    # Copy the file
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }
    Copy-Item -Path $file.FullName -Destination $destPath -Force

    # Track
    $batchBytes    += $file.Length
    $batchFileList += $file.FullName
    $totalTransferred++

    # When batch is full (or last file), commit & push
    if ($batchBytes -ge $batchSizeB -or $file -eq $remaining[-1]) {
        $batchNum++
        $batchMB = [math]::Round($batchBytes / 1MB, 2)

        Write-Host "`n--- Batch $batchNum : $($batchFileList.Count) files | ${batchMB} MB ---" -ForegroundColor Yellow

        # git add changed files only (relative paths)
        git add -A 2>&1

        $commitMsg = "batch $batchNum : add $($batchFileList.Count) files (~${batchMB} MB) [$totalTransferred/$($allFiles.Count) total]"
        $gitStatus = git status --porcelain 2>&1
        if ($gitStatus) {
            git commit -m $commitMsg 2>&1
            Write-Host "Pushing batch $batchNum ..." -ForegroundColor Cyan
            $pushResult = git push origin main 2>&1
            Write-Host $pushResult
            if ($LASTEXITCODE -ne 0) {
                Write-Host "Push failed for batch $batchNum ! Retrying once..." -ForegroundColor Red
                Start-Sleep -Seconds 5
                git push origin main 2>&1
                if ($LASTEXITCODE -ne 0) {
                    Write-Host "Push failed again. Saving progress and exiting. Re-run the script to resume." -ForegroundColor Red
                    # Save progress so far
                    $batchFileList | ForEach-Object { Add-Content $progressFile $_ }
                    exit 1
                }
            }
            Write-Host "Batch $batchNum pushed OK." -ForegroundColor Green
        } else {
            Write-Host "No git changes to commit in batch $batchNum (files may already be committed)." -ForegroundColor Gray
        }

        # Save progress after each successful batch
        $batchFileList | ForEach-Object { Add-Content $progressFile $_ }

        # Reset batch tracking
        $batchBytes    = 0
        $batchFileList = @()
    }
}

Write-Host "`n=== ALL DONE! $totalTransferred files transferred and pushed to stressdetection12. ===" -ForegroundColor Green
# Clean up progress file
Remove-Item $progressFile -ErrorAction SilentlyContinue
