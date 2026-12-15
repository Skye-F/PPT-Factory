param([Parameter(Mandatory=$true)][string]$Source,[Parameter(Mandatory=$true)][string]$OutputDir)
# A separate real-host check: media embedding and browser playback do not prove this.
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$inputPath=[IO.Path]::GetFullPath($Source);$output=[IO.Path]::GetFullPath($OutputDir)
foreach ($candidate in @($inputPath,$output)) {
 $ok=$false
 foreach ($relative in @('projects','tests/e2e/output')) {if ($candidate.StartsWith((Join-Path $root $relative)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {$ok=$true}}
 if (-not $ok) {throw 'Use owned test input and new output subdirectories'}
 $ancestor=[IO.DirectoryInfo]::new($candidate)
 while ($null -ne $ancestor) {if ($ancestor.Exists -and ($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Linked test paths are not supported'};$ancestor=$ancestor.Parent}
}
if (Test-Path -LiteralPath $output) {throw 'Preserve previous evidence; use a new output'}
if (@(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue).Count) {throw 'Preserve the existing PowerPoint session'}
New-Item -ItemType Directory -Path $output | Out-Null
$app=$null;$deck=$null;$window=$null;$view=$null;$player=$null;$settings=$null;$shape=$null;$slide=$null;$owned=$false
$started=Get-Date;$report=@{status='failed';stage='open';timestamp=$started.ToString('o');source=$inputPath;checks=@();scope='isolated native PowerPoint Player API; not WorkBuddy or receiving environment'}
try {
 $app=New-Object -ComObject PowerPoint.Application
 $processes=@(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue)
 if ($processes.Count -ne 1) {throw 'Cannot identify an isolated PowerPoint instance'}
 $owned=$true;$report.powerpoint_pid=$processes[0].Id
 [IO.File]::WriteAllText((Join-Path $output 'worker-state.json'),(@{owned=$true;powerpoint_pid=$processes[0].Id;start_ticks=$processes[0].StartTime.ToUniversalTime().Ticks}|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
 $sha=[Security.Cryptography.SHA256]::Create()
 try {$report.source_sha256=([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($inputPath)))).Replace('-','').ToLower()} finally {$sha.Dispose()}
 $deck=$app.Presentations.Open($inputPath,$true,$false,$false)
 $settings=$deck.SlideShowSettings;$settings.ShowType=2;$settings.ShowWithAnimation=$true
 $report.stage='native_player';$window=$settings.Run();$view=$window.View
 foreach ($slide in $deck.Slides) {
  foreach ($shape in $slide.Shapes) {
   if ($shape.Type -eq 16 -and $shape.MediaType -eq 3) {
    $view.GotoSlide($slide.SlideIndex);Start-Sleep -Milliseconds 350
    $player=$view.Player($shape.Id);$player.CurrentPosition=0;$before=[int]$player.CurrentPosition;$player.Play()
    Start-Sleep -Milliseconds 550
    $state=[int]$player.State;$after=[int]$player.CurrentPosition;$player.Pause()
    $check=@{slide=$slide.SlideIndex;shape_id=$shape.Id;before_ms=$before;after_ms=$after;state=$state;advanced=($after -gt $before);observed_at=(Get-Date).ToString('o')}
    $report.checks+=@($check)
    [Runtime.InteropServices.Marshal]::FinalReleaseComObject($player)|Out-Null;$player=$null
    if (-not $check.advanced -or $state -ne 0) {throw 'Native media player did not advance in playing state'}
   }
   [Runtime.InteropServices.Marshal]::FinalReleaseComObject($shape)|Out-Null;$shape=$null
  }
  [Runtime.InteropServices.Marshal]::FinalReleaseComObject($slide)|Out-Null;$slide=$null
 }
 if ($report.checks.Count -ne 2) {throw 'Expected two embedded sample video objects'}
 $report.status='passed';$report.stage='complete';$report.audio='not_applicable_silent_fixture';$report.screen_visual='not_observed_use_separate_visual_review'
} catch {$report.status='failed';$report.error=$_.Exception.Message}
finally {
 if ($null -ne $view) {try {$view.Exit()} catch {$report.cleanup_error=$_.Exception.Message}}
 foreach ($reference in @($player,$shape,$slide,$view,$window,$settings)) {if ($null -ne $reference -and [Runtime.InteropServices.Marshal]::IsComObject($reference)) {[Runtime.InteropServices.Marshal]::FinalReleaseComObject($reference)|Out-Null}}
 if ($null -ne $deck) {
  try {
   $ownDeckStillOpen=$false
   for ($i=1;$i -le $app.Presentations.Count;$i++) {
    $candidate=$app.Presentations.Item($i)
    try {if ([IO.Path]::GetFullPath($candidate.FullName) -eq $inputPath) {$ownDeckStillOpen=$true}}
    finally {[Runtime.InteropServices.Marshal]::ReleaseComObject($candidate)|Out-Null}
   }
   if ($ownDeckStillOpen) {$deck.Close();$report.presentation_cleanup='closed_owned_deck'}
   else {$report.presentation_cleanup='already_closed_after_slide_show_exit'}
  } catch {$report.cleanup_error=$_.Exception.Message}
  [Runtime.InteropServices.Marshal]::FinalReleaseComObject($deck)|Out-Null
 }
 if ($owned -and $null -ne $app) {try {if ($app.Presentations.Count -eq 0) {$app.Quit()} else {$report.status='failed';$report.cleanup_error='User presentation appeared; application preserved'}} catch {$report.cleanup_error=$_.Exception.Message}}
 if ($null -ne $app) {[Runtime.InteropServices.Marshal]::FinalReleaseComObject($app)|Out-Null}
 if ($report.cleanup_error) {$report.status='failed'}
 [GC]::Collect();[GC]::WaitForPendingFinalizers();$report.duration_ms=[int]((Get-Date)-$started).TotalMilliseconds
 $json=$report|ConvertTo-Json -Depth 8;[IO.File]::WriteAllText((Join-Path $output 'readback.json'),$json,[Text.UTF8Encoding]::new($false))
 $savedText=[IO.File]::ReadAllText((Join-Path $output 'readback.json'),[Text.Encoding]::UTF8)
 $saved=$savedText|ConvertFrom-Json
 if ($savedText -ne $json -or $saved.checks.Count -ne $report.checks.Count -or $saved.status -ne $report.status -or $saved.source_sha256 -ne $report.source_sha256) {
  $report.status='failed';$report.stage='report_readback';$report.error='Persisted report read-back mismatch'
  [IO.File]::WriteAllText((Join-Path $output 'readback.json'),($report|ConvertTo-Json -Depth 8),[Text.UTF8Encoding]::new($false))
 }
}
if ($report.status -eq 'passed') {exit 0} else {exit 1}
