# force_push_ignored.ps1
# Force-adds all git-ignored files in stressdetection12 in ~50 MB batches and pushes.

$repoRoot   = "c:\Users\Lenovo\Desktop\stress-detection-1234\stressdetection12"
$limitBytes = 50 * 1024 * 1024

Set-Location $repoRoot

Write-Host "=== Collecting git-ignored / untracked files ===" -ForegroundColor Cyan

# Get all files not currently tracked by git (includes ignored ones)
$allFiles = Get-ChildItem -Path $repoRoot -Recurse -File | Where-Object {
    $_.FullName -notmatch '\\\.git\\'
} | Sort-Object Length

# Filter to only files git doesn't know about (untracked OR ignored)
$untrackedFiles = @()
foreach ($f in $allFiles) {
    $rel = $f.FullName.Substring($repoRoot.Length).TrimStart('\').Replace('\','/')
    $gitCheck = git ls-files --error-unmatch $rel 2>&1
    if ($LASTEXITCODE -ne 0) {
        $untrackedFiles += $f
    }
}

Write-Host ("Files to force-add: " + $untrackedFiles.Count)
if ($untrackedFiles.Count -eq 0) {
    Write-Host "Nothing to do - all files already tracked." -ForegroundColor Green
    exit 0
}

$totalBytes = ($untrackedFiles | Measure-Object -Property Length -Sum).Sum
Write-Host ("Total size : " + [math]::Round($totalBytes/1073741824,3) + " GB")

# Resume support
$progressFile = Join-Path $repoRoot "force_progress.txt"
$doneFiles    = @{}
if (Test-Path $progressFile) {
    Write-Host "Resuming from previous run..." -ForegroundColor Yellow
    Get-Content $progressFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -ne "") { $doneFiles[$line] = $true }
    }
    Write-Host ("Already pushed: " + $doneFiles.Count + " files")
}

$remaining = @($untrackedFiles | Where-Object { -not $doneFiles.ContainsKey($_.FullName) })
Write-Host ("Remaining: " + $remaining.Count + " files")

if ($remaining.Count -eq 0) {
    Write-Host "All files already pushed." -ForegroundColor Green
    exit 0
}

$batchNum      = 0
$batchBytes    = 0
$batchList     = [System.Collections.Generic.List[string]]::new()
$totalDone     = $doneFiles.Count
$totalCount    = $untrackedFiles.Count

for ($i = 0; $i -lt $remaining.Count; $i++) {
    $file = $remaining[$i]
    $rel  = $file.FullName.Substring($repoRoot.Length).TrimStart('\')

    # Force-add this specific file (bypasses .gitignore)
    git add -f $rel 2>&1 | Out-Null

    $batchBytes += $file.Length
    $batchList.Add($file.FullName)
    $totalDone++
    $isLast = ($i -eq ($remaining.Count - 1))

    if (($batchBytes -ge $limitBytes) -or $isLast) {
        $batchNum++
        $bmbStr   = ([math]::Round($batchBytes / 1048576, 2)).ToString()
        $cntStr   = ($batchList.Count).ToString()
        $doneStr  = $totalDone.ToString()
        $totalStr = $totalCount.ToString()

        Write-Host ("--- Batch " + $batchNum + " : " + $cntStr + " files, " + $bmbStr + " MB [" + $doneStr + "/" + $totalStr + "] ---") -ForegroundColor Yellow

        $status = git status --porcelain 2>&1
        if ($status) {
            $commitMsg = "force-add batch " + $batchNum + " : " + $cntStr + " files " + $bmbStr + " MB [" + $doneStr + " of " + $totalStr + "]"
            git commit -m $commitMsg 2>&1 | Out-Null

            Write-Host ("Pushing batch " + $batchNum + "...") -ForegroundColor Cyan
            $pushOut = git push origin main 2>&1
            Write-Host $pushOut

            if ($LASTEXITCODE -ne 0) {
                Write-Host "Push failed - retrying in 10 seconds..." -ForegroundColor Red
                Start-Sleep -Seconds 10
                $pushOut = git push origin main 2>&1
                Write-Host $pushOut
                if ($LASTEXITCODE -ne 0) {
                    Write-Host "Push still failed. Saving progress and stopping." -ForegroundColor Red
                    $batchList | ForEach-Object { Add-Content $progressFile $_ }
                    exit 1
                }
            }
            Write-Host ("Batch " + $batchNum + " pushed OK.") -ForegroundColor Green
        } else {
            Write-Host "No staged changes in this batch." -ForegroundColor Gray
        }

        $batchList | ForEach-Object { Add-Content $progressFile $_ }
        $batchBytes = 0
        $batchList.Clear()
    }
}

Write-Host ("=== ALL DONE: " + $totalDone + " files force-pushed. ===") -ForegroundColor Green
Remove-Item $progressFile -ErrorAction SilentlyContinue