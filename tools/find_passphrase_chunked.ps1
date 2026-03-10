$inputFile = "$env:USERPROFILE\Desktop\pagefile.sys"
$outputFile = "$env:USERPROFILE\Desktop\hex_candidates.txt"
$chunkSize = 4GB
$overlap = 64
$results = @{}

$stream = [System.IO.File]::OpenRead($inputFile)
$fileSize = $stream.Length
$chunkNum = 0

Write-Host "File size: $([math]::Round($fileSize / 1GB, 2)) GB"

while ($stream.Position -lt $fileSize) {
    $chunkNum++
    $readSize = [math]::Min($chunkSize + $overlap, $fileSize - $stream.Position)
    $buffer = New-Object byte[] $readSize
    $bytesRead = $stream.Read($buffer, 0, $readSize)

    Write-Host "Chunk $chunkNum : $bytesRead bytes read..."

    $text = [System.Text.Encoding]::ASCII.GetString($buffer, 0, $bytesRead)
    $matches = [regex]::Matches($text, '[0-9a-f]{32}')

    foreach ($m in $matches) {
        $results[$m.Value] = $true
    }

    Write-Host "  Found $($matches.Count) matches (unique total: $($results.Count))"

    $buffer = $null
    $text = $null
    [GC]::Collect()

    if ($stream.Position -lt $fileSize) {
        $stream.Position = $stream.Position - $overlap
    }
}

$stream.Close()

$results.Keys | Sort-Object | Out-File $outputFile -Encoding UTF8
Write-Host ""
Write-Host "Done. $($results.Count) unique candidates saved to $outputFile"
