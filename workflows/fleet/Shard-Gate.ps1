<#
Shard-Gate.ps1 — run one gate script as N concurrent CPU-pinned shards and pool the result.

Each shard is an independent process with its own unseeded RNG, so N shards of
--games G give an N*G-game pooled sample instead of one noisy G-game run. This is
how a Claude worker converts "one gate takes 4 minutes" into "20 cores of evidence".

  .\Shard-Gate.ps1 -Script scripts\gate_archaludon.py -Games 50 -Suite meta_fast -Role arch
  .\Shard-Gate.ps1 -Script scripts\ab_iono_lever.py -Shards 6 -Role iono -Extra @('--levers','none','tomato','--games','200')

Prints a POOLED summary line and writes JSON to fleet\state\<Label>.pooled.json
#>
param(
    [Parameter(Mandatory)][string]$Script,
    [string]$Role = 'arch',
    # CPU lane to pin the shards to. Defaults to -Role. -Role is the row's
    # PROVENANCE (who ran it; the arch floor only accepts role arch/director), and
    # before this existed the only way to borrow another lane's idle cores was to
    # lie about provenance -- which is how dir_r10_archmeta_B ended up invisible to
    # the arch authority. Borrow cores with -Lane, never with -Role.
    [string]$Lane = '',
    [int]$Shards = 0,
    [int]$Games = 40,
    [string]$Suite = '',
    [string[]]$Extra = @(),
    [hashtable]$Env = @{},
    [string]$Label = '',
    [int]$TimeoutMin = 45,
    # Extra minutes a shard may have AFTER -TimeoutMin, granted only while a CPU
    # probe shows it is still working (see the wait loop). A wedged shard is still
    # killed at -TimeoutMin, so this buys evidence without buying orphans. 0 = the
    # pre-r22 behaviour (kill at the deadline, no questions asked).
    [int]$GraceMin = 90,
    # Milliseconds between shard launches. Staggers the torch-import commit spike
    # that kills shards with WinError 1455 under fleet load (see the launch loop).
    [int]$StaggerMs = 1500,
    # Drop every ARCH_*/PTCG_* lever inherited from this shell before launching, so
    # the run is provably the default build. Use this for any run meant to serve as
    # ship authority in director_gate.py.
    [switch]$ClearLeverEnv
)

. (Join-Path $PSScriptRoot 'Fleet-Common.ps1')

if (-not $FLEET_ROLES[$Role]) { throw "unknown role '$Role' (known: $($FLEET_ROLES.Keys -join ', '))" }
if (-not $Lane) { $Lane = $Role }
$cfg = $FLEET_ROLES[$Lane]
if (-not $cfg) { throw "unknown lane '$Lane' (known: $($FLEET_ROLES.Keys -join ', '))" }
if ($Shards -le 0) { $Shards = $cfg.Shards }
if (-not $Label) { $Label = "{0}_{1}" -f $Role, ([IO.Path]::GetFileNameWithoutExtension($Script)) }

$stamp   = Get-Date -Format 'yyyyMMdd_HHmmss'
$outDir  = Join-Path $FLEET_LOGS "$Label`_$stamp"
New-Item -ItemType Directory -Force $outDir | Out-Null

$argsBase = @('-u', $Script)
if ($Games -gt 0 -and $Extra -notcontains '--games') { $argsBase += @('--games', "$Games") }
if ($Suite) { $argsBase += @('--suite', $Suite) }
$argsBase += $Extra

$laneNote = if ($Lane -ne $Role) { " (cpu lane: $Lane, core $($cfg.Core))" } else { '' }
Write-Host "[shard] $Role x$Shards$laneNote : python $($argsBase -join ' ')" -ForegroundColor Cyan

# Grace probe tuning. 30 s is long enough that scheduler jitter cannot fake 5 s of
# CPU (a shard pinned to one core and getting even 17% of it clears the bar) and
# short enough that a wedged shard is reaped within half a minute of its deadline.
$GRACE_PROBE_SEC   = 30
$GRACE_MIN_CPU_SEC = 5.0

# crustle s2r20 rec1, the free one: -TimeoutMin defaults to 45 because that was
# calibrated on `meta` at 50 games/shard. At 1200 games/shard the measured p100 shard
# wall is 94 min, so the default is ~2x too short and it silently truncated two
# 9,600-game iono fleets. Warn at LAUNCH, when it is still free to fix -- do not
# change the default, because a short default is what reaps wedged shards on the many
# small fleets this box runs. ~10 games/min is the measured worst-case shard pace.
$tmoRecommend = [math]::Max(45, [math]::Ceiling($Games / 10.0))
if ($TimeoutMin -lt $tmoRecommend) {
    $budget = $TimeoutMin + $GraceMin
    $note = if ($budget -ge $tmoRecommend) {
        "-GraceMin $GraceMin covers it (working shards get $budget min), but a WEDGED shard still dies at $TimeoutMin."
    } else {
        "AND -GraceMin $GraceMin does NOT cover it (total budget $budget min). Shards WILL be killed mid-game and one lost shard voids the whole row for every floor."
    }
    Write-Warning "[shard] -TimeoutMin $TimeoutMin is below the measured p100 shard wall for $Games games/shard (~$tmoRecommend min). $note"
}

if ($ClearLeverEnv) {
    foreach ($e in @(([Environment]::GetEnvironmentVariables('Process')).Keys)) {
        if (@('PTCG_SHARD', 'PTCG_ROOT', 'PTCG_QUIET') -contains $e) { continue }
        if ($e -match '^(ARCH_|PTCG_)' -and -not $Env.ContainsKey($e)) {
            [Environment]::SetEnvironmentVariable($e, $null, 'Process')
        }
    }
}

# ---- build fingerprint (see Get-FleetBuildFingerprint in Fleet-Common.ps1) ----
# Snapshot BEFORE the shards start and again after they exit. If a lane edits the
# brain mid-fleet the two differ and the row is marked build_stable=false, which
# bars it from cross-fleet pooling -- otherwise half the shards measure one build
# and half another and the pooled se hides it.
$fpBuildStart = Get-FleetBuildFingerprint
$fpInstr      = Get-FleetInstrumentFingerprint -Script $Script
Write-Host "[shard] build_fp=$fpBuildStart instr_fp=$fpInstr" -ForegroundColor DarkGray

# Shards used to be launched in a tight loop, so every shard imported torch in the
# same second. Physical RAM was never the constraint (39 GB free when this bit);
# the Windows COMMIT limit was -- torch's CUDA DLL load charges a large reserve
# against commit, and N simultaneous imports spike straight through it, killing
# shards with WinError 1455 before they play a game. On 2026-08-02 that cost 3/8
# iono shards and 4/8 crustle_flg shards. A short stagger flattens the spike for
# ~12s on a fleet that runs 10-25 minutes. -StaggerMs 0 restores the old behaviour.
$procs = @()
for ($i = 0; $i -lt $Shards; $i++) {
    $so = Join-Path $outDir "shard$i.out"
    $se = Join-Path $outDir "shard$i.err"
    foreach ($k in $Env.Keys) { [Environment]::SetEnvironmentVariable($k, $Env[$k], 'Process') }
    [Environment]::SetEnvironmentVariable('PTCG_SHARD', "$i", 'Process')
    $p = Start-Process -FilePath $FLEET_PY -ArgumentList $argsBase `
            -WorkingDirectory $FLEET_CODE -PassThru -NoNewWindow `
            -RedirectStandardOutput $so -RedirectStandardError $se
    try { $p.ProcessorAffinity = Get-FleetAffinity -FirstCore $cfg.Core -Index $i } catch {}
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    $procs += [pscustomobject]@{ Proc = $p; Out = $so; Err = $se; Index = $i; Started = (Get-Date) }
    if ($StaggerMs -gt 0 -and $i -lt $Shards - 1) { Start-Sleep -Milliseconds $StaggerMs }
}

# ---- config provenance ----
# A pooled number is only usable as a SHIP FLOOR if we know which agent
# configuration produced it. Two ways a lever can be live without appearing in
# -Env: (a) the caller exported ARCH_* in the shell, (b) an earlier Shard-Gate
# call in this same session set it on the parent process and nothing ever unset
# it (see the loop above). So snapshot what the shards ACTUALLY inherited, not
# just what -Env asked for. director_gate.py refuses to use a row as arch ship
# authority unless env_effective is empty (= default build).  director 2026-07-31
# Infrastructure vars, not agent config: no Python in kaggle_pokemon branches on
# them, and Launch-Fleet exports PTCG_ROOT into every lane's shell -- counting those
# as "levers on" would make is_default_config permanently false for the whole fleet.
$FLEET_BENIGN_ENV = @('PTCG_SHARD', 'PTCG_ROOT', 'PTCG_QUIET')
$envEff = @{}
foreach ($e in ([Environment]::GetEnvironmentVariables('Process')).GetEnumerator()) {
    if ($FLEET_BENIGN_ENV -contains $e.Key) { continue }
    if ($e.Key -match '^(ARCH_|PTCG_)') {
        if ("$($e.Value)" -ne '') { $envEff[$e.Key] = "$($e.Value)" }
    }
}
$envAsked = @{}
foreach ($k in $Env.Keys) { if ("$($Env[$k])" -ne '') { $envAsked["$k"] = "$($Env[$k])" } }
if ($envEff.Count -gt 0) {
    Write-Host ("[shard] non-default config: " + (($envEff.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ' ')) -ForegroundColor Yellow
}

# ---- wait, with a PER-SHARD deadline (director r21, defect 17) ----
# This used to be ONE fleet-wide deadline ($deadline = now + TimeoutMin) that every
# shard waited against whatever was left of. So -TimeoutMin never meant "how long a
# shard may take", it meant "how long the whole fleet may take", and the last shard
# routinely got seconds. The kill did not take either: Start-Process launches the
# venv stub, which re-execs a Python312 grandchild (round 7), and .Kill($true) left
# that grandchild running.
#
# Measured cost, 2026-08-03: both iono_r21_*_bc53 fleets were declared dead at their
# 40/45-minute mark while 7 of 8 shards were still ALIVE. Those shards went on to
# finish normally 15-50 minutes later and wrote complete 1200-game results to disk
# with zero stderr. The rows still say no_output for all 7, so the r19
# incomplete-fleet filter refused them as floor authority -- correctly, given the
# row -- and 19,200 games of honest current-build evidence were discarded while the
# iono floor sat red by 0.25pp for want of exactly that evidence.
#
# A TIMEOUT IS NOT A SHARD LOSS. "The machine killed my shard before it started"
# and "my shard was still working when the clock ran out" have opposite remedies,
# and the second one can be falsified by the disk half an hour later.
#
# gputrain r20 (crustle s2r20 rec3): r21 landed the honest LABEL and the working
# kill, but not the grace, and shipping those two without this one INVERTED the
# defect. Before r21 the broken .Kill($true) leaked the grandchild, which is the only
# reason 16,800 games of the iono_r21_* pair were still on disk to be recovered.
# taskkill /T reaps that grandchild properly, so from r21 a timeout DESTROYS the
# games instead of mislabelling them -- strictly worse for evidence.
#
# So the deadline no longer decides on its own. On overrun we probe CPU time across
# the shard's process tree (Test-FleetShardWorking): a shard that is still burning
# CPU is grinding through its games and gets bounded grace, re-probed each round; a
# shard with no CPU progress is wedged and is killed exactly as before. Unmeasurable
# probes return $false, so a failing probe can never keep a shard alive.
#
# Priced by crustle, 248 shards / 32 fleets of 1200-game real_iono: shard wall time
# min/med/max = 1.6/10.5/94.0 min. -TimeoutMin 45 or 60 kills 15/248, 75 or 90 kills
# 3/248, 120 kills 0/248 -- and because POOLED_REQUIRE_COMPLETE_FLEET voids a row for
# ONE lost shard, 1.2% per-shard is 9.4% per-FLEET loss of floor eligibility. The
# default -GraceMin 90 puts a working shard's real budget at 45+90=135 min, past the
# measured p100, while a wedged shard still dies at 45.
$timedOut = @()
$graced = @()
$graceExpired = @()
foreach ($x in $procs) {
    $ms = [Math]::Max(1000, ($x.Started.AddMinutes($TimeoutMin) - (Get-Date)).TotalMilliseconds)
    if ($x.Proc.WaitForExit([int]$ms)) { continue }

    # ---- grace: is it working, or wedged? ----
    $graceUsedSec = 0
    $wasGraced = $false
    while ($GraceMin -gt 0 -and $graceUsedSec -lt ($GraceMin * 60)) {
        $probeStart = Get-Date
        # Test-FleetShardWorking itself sleeps $GRACE_PROBE_SEC, so the probe window
        # doubles as the grace increment -- no extra Start-Sleep, and a shard that
        # finishes mid-probe is caught by the HasExited check right after it.
        $working = Test-FleetShardWorking -RootPid $x.Proc.Id -ProbeSec $GRACE_PROBE_SEC -MinCpuSec $GRACE_MIN_CPU_SEC
        $graceUsedSec += [int]((Get-Date) - $probeStart).TotalSeconds
        if ($x.Proc.HasExited) {
            Write-Host ("[shard] shard $($x.Index) FINISHED during grace (+{0:N1} min past -TimeoutMin $TimeoutMin) - games kept" -f ($graceUsedSec / 60)) -ForegroundColor Green
            $graced += $x.Index
            $wasGraced = $true
            break
        }
        if (-not $working) {
            Write-Warning "shard $($x.Index) burned < $GRACE_MIN_CPU_SEC s CPU in $GRACE_PROBE_SEC s -> WEDGED, not working"
            break
        }
        Write-Host ("[shard] shard $($x.Index) still WORKING past its deadline - granting grace ({0:N1}/{1} min used)" -f ($graceUsedSec / 60), $GraceMin) -ForegroundColor Yellow
    }
    if ($wasGraced) { continue }
    if ($GraceMin -gt 0 -and $graceUsedSec -ge ($GraceMin * 60)) {
        Write-Warning "shard $($x.Index) was STILL WORKING when -GraceMin $GraceMin ran out - its games are about to be destroyed. Re-run with a larger -TimeoutMin/-GraceMin."
        $graceExpired += $x.Index
    }

    Write-Warning "shard $($x.Index) exceeded -TimeoutMin $TimeoutMin -> killing tree (pid $($x.Proc.Id))"
    $timedOut += $x.Index
    try { $x.Proc.Kill($true) } catch {}
    # .Kill($true) has been observed NOT to reap the Python312 re-exec grandchild.
    # taskkill /T walks the real tree. Verify rather than assume -- a shard that
    # survives its own kill keeps burning a core and slows every other fleet, which
    # is how one 20-hour orphan was still running a 300-game job this morning.
    if (-not $x.Proc.WaitForExit(5000)) {
        & taskkill.exe /PID $x.Proc.Id /T /F 2>&1 | Out-Null
        if (-not $x.Proc.WaitForExit(5000)) {
            Write-Warning "shard $($x.Index) SURVIVED its kill (pid $($x.Proc.Id)) - still burning cores"
        }
    }
}

if ($graced.Count -gt 0) {
    Write-Host ("[shard] GRACED {0}/{1} shard(s) past -TimeoutMin {2}: {3} - their games are in the pool instead of destroyed" -f `
        $graced.Count, $Shards, $TimeoutMin, ($graced -join ',')) -ForegroundColor Green
}
# The second half of rec3. A shard that exited during grace flushed its stdout on
# exit, but Start-Process wrote that file through a handle this process does not own,
# so give the filesystem a moment before the parse loop reads it -- the whole point of
# the grace path is that these bytes exist, and reading a beat too early would throw
# them away for exactly the reason the grace was granted.
if ($graced.Count -gt 0 -or $timedOut.Count -gt 0) { Start-Sleep -Seconds 3 }

$fpBuildEnd = Get-FleetBuildFingerprint
if ($fpBuildEnd -ne $fpBuildStart) {
    Write-Warning "agent source changed DURING this fleet ($fpBuildStart -> $fpBuildEnd): row not poolable"
}

# ---- pool ----
$rx  = [regex]'OVERALL \(gated\)\s+([0-9.]+)%'
$rx2 = [regex]'(?im)^\s*(?:overall|pooled)\D{0,20}([0-9]+\.[0-9])\s*%'
$vals = @()
$rows = @()
foreach ($x in $procs) {
    # -Raw on an empty file yields $null, and [regex]::Match($null) throws
    # ArgumentNullException -> the whole pool crashes instead of reporting
    # NO PARSE. Coalesce to '' (arch, 2026-07-31).
    $txt = if (Test-Path $x.Out) { Get-Content $x.Out -Raw } else { '' }
    if ($null -eq $txt) { $txt = '' }
    $m = $rx.Match($txt); if (-not $m.Success) { $m = $rx2.Match($txt) }
    $v = if ($m.Success) { [double]$m.Groups[1].Value } else { $null }
    if ($null -ne $v) { $vals += $v }
    $rows += [pscustomobject]@{ shard = $x.Index; wr = $v; exit = $x.Proc.ExitCode; out = $x.Out }
}

$rows | Format-Table -AutoSize | Out-String | Write-Host

# ---- why did shards die? (director r17) ----
# Classify the losses instead of just counting them: a shard killed by the commit
# limit before it played a game means the MACHINE was oversubscribed, which is an
# operator error the next fleet can avoid, whereas a crash inside the agent is a
# code bug. Those need opposite responses and the row must say which it was.
$shardLossReasons = @()
foreach ($x in $procs) {
    if ($rows | Where-Object { $_.shard -eq $x.Index -and $null -ne $_.wr }) { continue }
    $etxt = if (Test-Path $x.Err) { Get-Content $x.Err -Raw -ErrorAction SilentlyContinue } else { '' }
    if ($null -eq $etxt) { $etxt = '' }
    # r21 defect 17: check timeout FIRST. A shard killed at the deadline usually
    # writes nothing to stderr, so it used to fall through to the `no_output`
    # else-branch and be reported as a death. That is the false statement that cost
    # two iono fleets their floor eligibility.
    $why = if ($timedOut -contains $x.Index) {
        'timeout'
    } elseif ($etxt -match 'WinError 1455|paging file|OpenBLAS error: Memory allocation') {
        'oom_commit_limit'
    } elseif ($etxt -match 'MemoryError|Cannot allocate') { 'oom_python' }
    elseif ($etxt.Trim().Length -gt 0) { 'error' }
    else { 'no_output' }
    $shardLossReasons += "shard$($x.Index)=$why"
}
if ($shardLossReasons.Count -gt 0) {
    Write-Host ("[shard] LOST {0}/{1} shard(s): {2}" -f $shardLossReasons.Count, $Shards, ($shardLossReasons -join ' ')) -ForegroundColor Red
    if ($shardLossReasons -match 'oom_commit_limit') {
        Write-Host "[shard] commit-limit OOM: too many concurrent torch imports. Run fewer fleets at once or lower -Shards; this fleet is SMALLER than you asked for." -ForegroundColor Red
    }
    if ($shardLossReasons -match 'timeout') {
        Write-Host "[shard] TIMEOUT, not death: -TimeoutMin $TimeoutMin was shorter than this fleet's actual pace. Those shards were ALIVE and working when they were killed. Re-run with a larger -TimeoutMin or fewer concurrent fleets. Do NOT read this as the machine killing your shards." -ForegroundColor Red
    }
}

if ($vals.Count -eq 0) {
    Write-Host "POOLED $Label : NO PARSE (see $outDir)" -ForegroundColor Red
    $e0 = Join-Path $outDir 'shard0.err'
    if (Test-Path $e0) { Get-Content $e0 -TotalCount 8 | ForEach-Object { Write-Host "  shard0.err: $_" -ForegroundColor DarkYellow } }
    exit 2
}
$st   = $vals | Measure-Object -Average -Minimum -Maximum
$mean = [math]::Round($st.Average, 2)
$sd   = if ($vals.Count -gt 1) {
    [math]::Round([math]::Sqrt((($vals | ForEach-Object { ($_ - $st.Average) * ($_ - $st.Average) } | Measure-Object -Sum).Sum) / ($vals.Count - 1)), 2)
} else { 0 }
$se   = if ($vals.Count -gt 1) { [math]::Round($sd / [math]::Sqrt($vals.Count), 2) } else { 0 }

$res = [ordered]@{
    label = $Label; role = $Role; cpu_lane = $Lane; script = $Script; suite = $Suite
    # -Extra carries --opponents/--levers, i.e. WHAT was measured. Without it a row
    # with -Suite '' is indistinguishable from any other suite-less run, so a floor
    # that reads pooled_history by opponent (iono) has no machine-checkable
    # provenance and would have to trust the label string. director 2026-07-31.
    extra = $Extra
    shards = $Shards; parsed = $vals.Count
    # director r17: shards die silently. Under load every shard imports torch at
    # once and Windows returns WinError 1455 (commit limit) / OpenBLAS OOM before a
    # single game is played, so the fleet reports its SURVIVORS as though that were
    # the fleet size. dir_r17_cflg_3720 launched 8, parsed 4, and would still have
    # been floor-eligible (min_shards=4) with nothing in the row saying half of it
    # never started. `shards` and `parsed` already carried the facts; nothing read
    # them. shards_lost makes it a first-class field and the warning below makes it
    # impossible to miss at the console.
    shards_lost = ($Shards - $vals.Count)
    shard_loss_reasons = $shardLossReasons
    # director r21 defect 17: a shard that was still running when the fleet's clock
    # ran out is NOT a dead shard, and the two need opposite responses. shards_lost
    # alone cannot tell them apart, and for two iono fleets it reported 7 live
    # shards as no_output. -TimeoutMin is recorded so a reader can see what budget
    # produced the row instead of inferring it.
    shards_timed_out = $timedOut.Count
    timeout_min = $TimeoutMin
    # gputrain r20: shards_graced counts shards that overran -TimeoutMin, PROVED they
    # were still burning CPU, and finished inside -GraceMin. Those are complete
    # 1200-game results that r21 would have destroyed, so a row with
    # shards_graced > 0 and shards_lost = 0 is a row the fleet only has because of the
    # grace path. shards_grace_expired is the honest opposite: still working when the
    # grace ran out, games destroyed -- if that is non-zero, raise the budget and
    # re-run rather than reporting the row.
    shards_graced = $graced.Count
    shards_grace_expired = $graceExpired.Count
    grace_min = $GraceMin
    games_per_shard = $Games; total_games_approx = $Games * $vals.Count
    mean = $mean; sd = $sd; stderr = $se
    env_effective = $envEff; env_asked = $envAsked
    is_default_config = ($envEff.Count -eq 0)
    min = [math]::Round($st.Minimum, 2); max = [math]::Round($st.Maximum, 2)
    ci95_low = [math]::Round($mean - 1.96 * $se, 2); ci95_high = [math]::Round($mean + 1.96 * $se, 2)
    build_fp = $fpBuildEnd; build_fp_start = $fpBuildStart
    build_stable = ($fpBuildEnd -eq $fpBuildStart)
    instr_fp = $fpInstr; fp_scope_v = $FLEET_FP_SCOPE_V
    values = $vals; ts = (Get-Date -Format o); log_dir = $outDir
}
$json = ($res | ConvertTo-Json -Depth 5)
$json | Out-File (Join-Path $FLEET_STATE "$Label.pooled.json") -Encoding utf8
$historyPath = Join-Path $FLEET_STATE 'pooled_history.jsonl'
$historyLine = ($res | ConvertTo-Json -Depth 5 -Compress)
$historyAppended = $false
for ($attempt = 0; $attempt -lt 5 -and -not $historyAppended; $attempt++) {
    if (Enter-FleetLock -Name 'pooled_history_append' -TimeoutSec 30) {
        try {
            Add-Content -LiteralPath $historyPath -Value $historyLine
            $historyAppended = $true
        } finally {
            Exit-FleetLock -Name 'pooled_history_append'
        }
    }
    if (-not $historyAppended) {
        Start-Sleep -Milliseconds (200 * ($attempt + 1))
    }
}
if (-not $historyAppended) {
    throw "failed to append pooled row to $historyPath after retries"
}

$lossNote = if ($res.shards_lost -gt 0) { " LOST=$($res.shards_lost)/$Shards" } else { '' }
Write-Host ("POOLED {0}: mean={1}% sd={2} se={3} ci95=[{4},{5}] n_shards={6}{9} ~{7} games build={8}" -f `
    $Label, $mean, $sd, $se, $res.ci95_low, $res.ci95_high, $vals.Count, $res.total_games_approx, $fpBuildEnd, $lossNote) `
    -ForegroundColor $(if ($res.shards_lost -gt 0) { 'Yellow' } else { 'Green' })
