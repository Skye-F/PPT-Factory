param(
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][string]$OutputDir
)
$ErrorActionPreference = 'Stop'
function Get-TextMeasurements($item, [string]$identity) {
    $result = @()
    if ($item.Type -eq 6) {
        for ($g=1; $g -le $item.GroupItems.Count; $g++) {
            $child = $item.GroupItems.Item($g)
            try { $result += @(Get-TextMeasurements $child ($identity + '/' + $child.Id)) }
            finally { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($child) }
        }
    } elseif ($item.HasTextFrame -and $item.TextFrame.HasText) {
        $frame = $null; $range = $null; $font = $null
        try {
            $frame = $item.TextFrame
            $range = $frame.TextRange
            $font = $range.Font
            $availableWidth = [double]$item.Width - $frame.MarginLeft - $frame.MarginRight
            $availableHeight = [double]$item.Height - $frame.MarginTop - $frame.MarginBottom
            $result += @{ object_path=$identity; text=$range.Text; font_size=[double]$font.Size;
                bound_width=[double]$range.BoundWidth; bound_height=[double]$range.BoundHeight;
                available_width=$availableWidth; available_height=$availableHeight;
                overflow=($range.BoundWidth -gt $availableWidth+1 -or $range.BoundHeight -gt $availableHeight+1) }
        } finally {
            foreach ($reference in @($font,$range,$frame)) {
                if ($null -ne $reference -and [System.Runtime.InteropServices.Marshal]::IsComObject($reference)) {
                    [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($reference)
                }
            }
        }
    }
    if ($item.HasTable) {
        for ($r=1; $r -le $item.Table.Rows.Count; $r++) {
            for ($c=1; $c -le $item.Table.Columns.Count; $c++) {
                $cellShape = $item.Table.Cell($r,$c).Shape
                try { $result += @(Get-TextMeasurements $cellShape ($identity + '/cell:' + ($r-1) + ':' + ($c-1))) }
                finally { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($cellShape) }
            }
        }
    }
    return $result
}

$started = Get-Date
$app = $null
$ownsApp = $false
$deck = $null
$stage = 'validate_input'
$report = @{ status='failed'; stage=$stage; source=$Source; timestamp=$started.ToString('o') }
$output = [System.IO.Path]::GetFullPath($OutputDir)
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$allowedRoots = @((Join-Path $projectRoot 'projects'), (Join-Path $projectRoot 'tests/e2e/output'))
$allowed = $false
foreach ($root in $allowedRoots) {
    $prefix = [System.IO.Path]::GetFullPath($root) + [System.IO.Path]::DirectorySeparatorChar
    if ($output.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) { $allowed = $true }
}
if (-not $allowed) { throw 'Output directory must be inside projects or tests/e2e/output' }
$ancestor = [System.IO.DirectoryInfo]::new($output)
while ($null -ne $ancestor) {
    if ($ancestor.Exists -and ($ancestor.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { throw 'Reparse output paths are not supported' }
    $ancestor = $ancestor.Parent
}
if ((Test-Path -LiteralPath $output) -and @(Get-ChildItem -LiteralPath $output).Count -gt 0) { throw 'Output directory must be new or empty' }
New-Item -ItemType Directory -Force -Path $output | Out-Null
try {
    $inputPath = (Resolve-Path -LiteralPath $Source).Path
    if ([System.IO.Path]::GetExtension($inputPath) -ne '.pptx') { throw 'Expected a .pptx input file' }
    if ($inputPath.StartsWith($output + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Input must be outside the render directory' }
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($inputPath)
    try { $report.source_sha256 = ([System.BitConverter]::ToString($hasher.ComputeHash($stream))).Replace('-', '') }
    finally { $stream.Dispose(); $hasher.Dispose() }
    $stage = 'powerpoint_session_check'
    if (@(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue).Count -gt 0) { throw 'PowerPoint is already running; close it before isolated E2E rendering' }
    $stage = 'powerpoint_open'
    $app = New-Object -ComObject PowerPoint.Application
    $processes = @(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue)
    if ($processes.Count -ne 1) { throw 'Cannot identify an isolated PowerPoint process' }
    $report.powerpoint_pid = $processes[0].Id
    $state = @{ powerpoint_pid=$processes[0].Id; start_ticks=$processes[0].StartTime.ToUniversalTime().Ticks; owned=$true; status='running' }
    [System.IO.File]::WriteAllText((Join-Path $output 'worker-state.json'), ($state | ConvertTo-Json), [System.Text.UTF8Encoding]::new($false))
    $ownsApp = $true
    $deck = $app.Presentations.Open($inputPath, $true, $false, $false)
    $stage = 'powerpoint_render'
    $deck.Export($output, 'PNG', 1600, 900)
    $stage = 'powerpoint_readback'
    $slides = @()
    foreach ($slide in $deck.Slides) {
        $texts = @()
        $tables = 0
        $charts = 0
        $tableCells = @()
        $chartValues = @()
        $chartLabels = @()
        $measurements = @()
        foreach ($shape in $slide.Shapes) {
            $measurements += @(Get-TextMeasurements $shape ([string]$shape.Id))
            if ($shape.HasTextFrame -and $shape.TextFrame.HasText) { $texts += $shape.TextFrame.TextRange.Text }
            if ($shape.HasTable) {
                $tables += 1
                for ($row=1; $row -le $shape.Table.Rows.Count; $row++) {
                    for ($column=1; $column -le $shape.Table.Columns.Count; $column++) {
                        $tableCells += $shape.Table.Cell($row, $column).Shape.TextFrame.TextRange.Text
                    }
                }
            }
            if ($shape.HasChart) {
                $charts += 1
                $chart = $shape.Chart
                $seriesCollection = $chart.SeriesCollection()
                for ($seriesIndex=1; $seriesIndex -le $seriesCollection.Count; $seriesIndex++) {
                    $series = $seriesCollection.Item($seriesIndex)
                    $chartValues += @($series.Values)
                    $chartLabels += @($series.XValues)
                    [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($series)
                    $series = $null
                }
                [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($seriesCollection)
                [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($chart)
                $seriesCollection = $null
                $chart = $null
            }
        }
        $notes = @()
        foreach ($noteShape in $slide.NotesPage.Shapes) {
            if ($noteShape.HasTextFrame -and $noteShape.TextFrame.HasText) { $notes += $noteShape.TextFrame.TextRange.Text }
        }
        $slides += @{ slide=$slide.SlideIndex; shapes=$slide.Shapes.Count; texts=$texts; tables=$tables; charts=$charts; table_cells=$tableCells; chart_values=$chartValues; chart_labels=$chartLabels; notes=$notes; measurements=$measurements }
    }
    $report.slides = $slides
    $report.slide_count = $deck.Slides.Count
    $report.png_count = @(Get-ChildItem -LiteralPath $output -Filter '*.PNG').Count
    $report.status = 'passed'
    $report.stage = 'complete'
} catch {
    $report.stage = $stage
    $report.error_type = $_.Exception.GetType().Name
    $report.error = $_.Exception.Message
} finally {
    $cleanupErrors = @()
    foreach ($reference in @($series, $seriesCollection, $chart, $noteShape, $shape, $slide)) {
        if ($null -ne $reference -and [System.Runtime.InteropServices.Marshal]::IsComObject($reference)) {
            try { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($reference) }
            catch { $cleanupErrors += $_.Exception.Message }
        }
    }
    $reference = $null
    $series = $null; $seriesCollection = $null; $noteShape = $null; $shape = $null; $slide = $null
    if ($null -ne $deck) {
        try { $deck.Close(); [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($deck) }
        catch { $cleanupErrors += $_.Exception.Message }
    }
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
    [System.GC]::Collect()
    if ($null -ne $app) {
        try {
            if ($ownsApp -and $app.Presentations.Count -eq 0) { $app.Quit() }
            elseif (-not $ownsApp) { $report.cleanup='manual_review_required' }
            [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($app)
        } catch { $cleanupErrors += $_.Exception.Message }
    }
    $report.cleanup_errors = $cleanupErrors
    if ($cleanupErrors.Count -gt 0 -and $report.status -eq 'passed') { $report.status='failed'; $report.stage='cleanup' }
    $report.duration_ms = [int]((Get-Date) - $started).TotalMilliseconds
    $json = $report | ConvertTo-Json -Depth 8
    $destination = Join-Path $output 'readback.json'
    [System.IO.File]::WriteAllText($destination, $json, [System.Text.UTF8Encoding]::new($false))
    $verified = [System.IO.File]::ReadAllText($destination, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($verified.status -ne $report.status) { throw 'Report read-back failed' }
    Write-Output $json
}
if ($report.status -ne 'passed') { exit 1 }
exit 0
