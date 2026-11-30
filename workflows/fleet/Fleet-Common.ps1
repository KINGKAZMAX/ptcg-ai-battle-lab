# Fleet-Common.ps1 — shared config for the PTCG multi-agent fleet
# i7-14700K: 20 cores / 28 threads. RTX 4080 SUPER 16GB. 64GB RAM.
# Core lanes are disjoint so concurrent shard fleets never fight for the same thread.

$ErrorActionPreference = 'Stop'

$Global:FLEET_ROOT   = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$Global:FLEET_DIR    = Join-Path $FLEET_ROOT 'source\fleet'
$Global:FLEET_CODE   = Join-Path $FLEET_ROOT 'source\project'
$Global:FLEET_PY     = if ($env:PTCG_PYTHON) { $env:PTCG_PYTHON } else { (Get-Command python).Source }
$Global:FLEET_STATE  = Join-Path $FLEET_DIR 'state'
$Global:FLEET_LOGS   = Join-Path $FLEET_DIR 'logs'
$Global:FLEET_LOCKS  = Join-Path $FLEET_DIR 'locks'

foreach ($d in @($FLEET_STATE, $FLEET_LOGS, $FLEET_LOCKS)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force $d | Out-Null }
}

# role -> shard count + first logical CPU of its lane
$Global:FLEET_ROLES = [ordered]@{
    'director' = @{ Shards = 1; Core = 0;  Desc = 'gates / ship / CAP / board (single writer of STATE + submits)' }
    'iono'     = @{ Shards = 6; Core = 1;  Desc = 'Iono matchup >=55% (current hard bottleneck, ceiling ~52%)' }
    'crustle'  = @{ Shards = 5; Core = 7;  Desc = 'min(flg,majkel) Crustle >=89% (variance killer)' }
    'arch'     = @{ Shards = 5; Core = 12; Desc = 'Archaludon overall >=83% + dual regression guard' }
    'gputrain' = @{ Shards = 2; Core = 17; Desc = 'RTX 4080 owner: MCTS / BC / oversampled-Iono training' }
    'intel'    = @{ Shards = 2; Core = 19; Desc = 'public notebooks + episode mining + opponent meta' }
}
# threads 21..27 left for the 6 claude CLIs, existing python loops and the OS

function Test-GrokActive {
    try {
        $p = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            $_.CommandLine -and ($_.CommandLine -match '(?i)\bgrok\b|xai')
        } | Select-Object -First 1
        return [bool]$p
    } catch {
        return $false
    }
}

function Test-FleetLockOwnerAlive {
    param([Parameter(Mandatory)][string]$Path)
    try {
        $txt = Get-Content -Path $Path -Raw -ErrorAction SilentlyContinue
        if ($txt -match 'pid=(\d+)') {
            return [bool](Get-Process -Id ([int]$Matches[1]) -ErrorAction SilentlyContinue)
        }
    } catch {}
    return $false
}

function Get-FleetAffinity {
    param([int]$FirstCore, [int]$Index)
    $threads = [Environment]::ProcessorCount
    $c = ($FirstCore + $Index) % $threads
    return [IntPtr]([int64]1 -shl $c)
}

# Cooperative file lock so two workers never edit the same file at once.
function Enter-FleetLock {
    param([Parameter(Mandatory)][string]$Name, [int]$TimeoutSec = 900)
    $path = Join-Path $FLEET_LOCKS "$Name.lock"
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $fs = [System.IO.File]::Open($path, 'CreateNew', 'Write', 'None')
            $w = New-Object System.IO.StreamWriter($fs)
            $owner = if ($env:FLEET_OWNER) { $env:FLEET_OWNER } else { 'claude' }
            $w.WriteLine("pid=$PID owner=$owner role=$env:FLEET_ROLE at=$(Get-Date -Format o)")
            $w.Flush(); $w.Dispose()
            return $true
        } catch {
            # Break stale locks only when the owner process is gone. Preserve live
            # Grok/xAI locks so local Grok terminals can cooperate safely.
            if (Test-Path $path) {
                $age = (Get-Date) - (Get-Item $path).CreationTime
                $txt = Get-Content -Path $path -Raw -ErrorAction SilentlyContinue
                $isGrok = $txt -match '(?i)owner=(grok|xai)|role=grok|grok|xai'
                $hasPid = $txt -match 'pid=(\d+)'
                $alive = Test-FleetLockOwnerAlive -Path $path
                if (-not $alive -and (($isGrok -and $age.TotalMinutes -gt 240) -or
                    (-not $isGrok -and ($hasPid -or $age.TotalMinutes -gt 30)))) {
                    Remove-Item $path -Force -ErrorAction SilentlyContinue
                }
            }
            Start-Sleep -Seconds 3
        }
    }
    return $false
}

# ---- build fingerprint -------------------------------------------------------
# A pooled row must record WHICH build produced it, otherwise cross-fleet pooling
# silently mixes brains: on 2026-07-31 eight rows all flagged is_default_config
# spanned the pre- and post-grimmsnarl agent and were indistinguishable, so the
# arch ship authority had to fall back to "newest single fleet" -- a lottery over
# shard seeds (4.06pp observed range on one unchanged build).
#   build_fp = the hero brain      (agent\** .py/.csv/.json/.npz)
#   instr_fp = the measuring device (eval\*.py + gate script + floor opponent decks)
# Two rows may be pooled only when BOTH match and fp_scope_v is equal.
# 16 hex chars = 64 bits: collision risk is nil at fleet scale.
$Global:FLEET_FP_SCOPE_V = 3
# Ship-authority suites only. `top6` and other scouting suites may refresh as intel
# tracks the live board; letting them into instr_fp would invalidate unrelated ship
# authority rows every episode-mining cycle.
$Global:FLEET_FLOOR_INSTRUMENT_SUITES = @('meta', 'dual')

function Get-FleetFileSetHash {
    param(
        [Parameter(Mandatory)][string[]]$Paths,
        [string[]]$Extensions = @('.py', '.csv', '.json', '.npz', '.yaml', '.yml')
    )
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $files = @()
        foreach ($p in $Paths) {
            if (Test-Path -LiteralPath $p -PathType Container) {
                $files += Get-ChildItem -LiteralPath $p -File -Recurse -ErrorAction SilentlyContinue
            } elseif (Test-Path -LiteralPath $p) {
                $files += Get-Item -LiteralPath $p -ErrorAction SilentlyContinue
            }
        }
        $files = $files |
            Where-Object { $_.FullName -notmatch '__pycache__' } |
            Where-Object { $Extensions -contains $_.Extension.ToLowerInvariant() } |
            Sort-Object -Property FullName -Unique
        $sb = New-Object System.Text.StringBuilder
        foreach ($f in $files) {
            $rel = $f.FullName
            if ($rel.StartsWith($FLEET_CODE, [StringComparison]::OrdinalIgnoreCase)) {
                $rel = $rel.Substring($FLEET_CODE.Length).TrimStart('\', '/')
            }
            $rel = $rel -replace '\\', '/'
            $h = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
            [void]$sb.Append($rel).Append(' ').Append($h).Append("`n")
        }
        if ($sb.Length -eq 0) { return 'nofiles' }
        $bytes = [Text.Encoding]::UTF8.GetBytes($sb.ToString())
        $hex = -join ($sha.ComputeHash($bytes) | ForEach-Object { $_.ToString('x2') })
        return $hex.Substring(0, 16)
    } catch {
        # Never let fingerprinting break a gate run: an absent fp makes
        # director_gate fall back to single-fleet authority (fail-safe, not
        # fail-open -- an unstamped row can never be POOLED with anything).
        return 'error'
    } finally {
        $sha.Dispose()
    }
}

function Get-FleetBuildFingerprint {
    return Get-FleetFileSetHash -Paths @(
        (Join-Path $FLEET_CODE 'agent'),
        (Join-Path $FLEET_CODE 'agent_decks\archaludon_ex_cinderace.csv'),
        (Join-Path $FLEET_CODE 'extracted_agents\sample_archaludon_75wr\main.py'),
        (Join-Path $FLEET_CODE 'artifacts\iono_rerank_v1.npz')
    )
}

function Get-FleetFloorInstrumentPaths {
    param([string]$Script = '')
    $paths = @((Join-Path $FLEET_CODE 'eval'))
    if ($Script) {
        $sp = if ([IO.Path]::IsPathRooted($Script)) { $Script } else { Join-Path $FLEET_CODE $Script }
        if (Test-Path -LiteralPath $sp) { $paths += $sp }
    }

    $registryPath = Join-Path $FLEET_CODE 'field\registry.json'
    if (Test-Path -LiteralPath $registryPath) {
        $paths += $registryPath
        try {
            $registry = Get-Content -Path $registryPath -Raw | ConvertFrom-Json
            $protected = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
            foreach ($suite in $Global:FLEET_FLOOR_INSTRUMENT_SUITES) {
                $suiteProp = $registry.suites.PSObject.Properties | Where-Object { $_.Name -eq $suite } | Select-Object -First 1
                if ($suiteProp -and $suiteProp.Value) {
                    foreach ($name in @($suiteProp.Value)) { [void]$protected.Add([string]$name) }
                }
            }
            foreach ($oppProp in @($registry.opponents.PSObject.Properties)) {
                $name = [string]$oppProp.Name
                $opp = $oppProp.Value
                $isProtected = $protected.Contains($name)
                if (-not $isProtected -and $opp.suites) {
                    foreach ($suite in @($opp.suites)) {
                        if ($Global:FLEET_FLOOR_INSTRUMENT_SUITES -contains [string]$suite) {
                            $isProtected = $true
                            break
                        }
                    }
                }
                if ($isProtected -and $opp.deck_path) {
                    $paths += Join-Path $FLEET_CODE ([string]$opp.deck_path)
                }
            }
        } catch {
            # registry.json itself is already in the hash; parse failures therefore
            # still move instr_fp and make the director reject older rows.
        }
    }
    return $paths
}

function Get-FleetInstrumentFingerprint {
    param([string]$Script = '')
    $paths = Get-FleetFloorInstrumentPaths -Script $Script
    # eval\ holds hundreds of .md/.txt reports that churn every round. Ship floors
    # depend on harness code plus the registry-selected opponent decks, so v3 hashes
    # exactly those files and ignores reports/mined scratch output.
    return Get-FleetFileSetHash -Paths $paths -Extensions @('.py', '.csv', '.json', '.yaml', '.yml')
}

function Exit-FleetLock {
    param([Parameter(Mandatory)][string]$Name)
    Remove-Item (Join-Path $FLEET_LOCKS "$Name.lock") -Force -ErrorAction SilentlyContinue
}

# ---- shard liveness probe (gputrain r20, crustle s2r20 rec3) ------------------
# A shard that overruns -TimeoutMin is in one of two states with OPPOSITE remedies:
# still grinding through its games (kill it and the games are gone), or wedged
# (kill it or it burns a core for hours). Until r21 Shard-Gate could not tell them
# apart, so it called both 'no_output'. r21 split the label; these two functions are
# what let it split the DECISION.
#
# Why CPU time and not the .out file: python -u only unbuffers its own streams, and
# gate_archaludon prints its OVERALL line once at the end, so a shard's .out sits at
# 0 bytes for its whole life. There is no progress signal on disk. CPU time is the
# only observable that separates working from wedged.
function Get-FleetTreeCpuSeconds {
    param([Parameter(Mandatory)][int]$RootPid)
    # Win32_Process reports Kernel/UserModeTime in 100-ns ticks. The work happens in
    # the Python312 grandchild that the venv stub re-execs (director r7), so the
    # stub's OWN cpu time is ~0 -- probing only $RootPid reads every live shard as
    # wedged. Walk the tree.
    $all = @()
    try {
        $all = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -OperationTimeoutSec 25 -ErrorAction Stop |
            Select-Object ProcessId, ParentProcessId, KernelModeTime, UserModeTime)
    } catch { return $null }
    if ($all.Count -eq 0) { return $null }

    $pending = New-Object System.Collections.Generic.Queue[int]
    $pending.Enqueue($RootPid)
    $seen = @{}
    $total = 0.0
    $found = 0
    while ($pending.Count -gt 0) {
        $cur = $pending.Dequeue()
        if ($seen.ContainsKey($cur)) { continue }
        $seen[$cur] = $true
        foreach ($p in $all) {
            if ($p.ProcessId -eq $cur) {
                $found++
                $total += ([double]$p.KernelModeTime + [double]$p.UserModeTime) / 1e7
            }
            if ($p.ParentProcessId -eq $cur -and -not $seen.ContainsKey([int]$p.ProcessId)) {
                $pending.Enqueue([int]$p.ProcessId)
            }
        }
    }
    # Nothing of the tree is alive any more. Not "wedged" -- unmeasurable. The caller
    # must not read $null as a licence to kill; there is nothing left to kill.
    if ($found -eq 0) { return $null }
    return $total
}

# Returns $true only on POSITIVE evidence of work: the tree burned >= $MinCpuSec of
# CPU across a $ProbeSec window. Unmeasurable (tree gone, CIM failed) returns $false,
# so the caller falls through to its existing kill path and the probe can never keep
# a shard alive by failing.
function Test-FleetShardWorking {
    param(
        [Parameter(Mandatory)][int]$RootPid,
        [int]$ProbeSec = 30,
        [double]$MinCpuSec = 5.0
    )
    $c1 = Get-FleetTreeCpuSeconds -RootPid $RootPid
    if ($null -eq $c1) { return $false }
    Start-Sleep -Seconds $ProbeSec
    $c2 = Get-FleetTreeCpuSeconds -RootPid $RootPid
    if ($null -eq $c2) { return $false }
    return (($c2 - $c1) -ge $MinCpuSec)
}
