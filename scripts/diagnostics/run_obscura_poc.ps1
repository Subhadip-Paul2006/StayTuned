<#
.SYNOPSIS
    Standalone Windows PowerShell 5.1 diagnostic POC runner for the Obscura browser engine.

.DESCRIPTION
    Downloads (non-admin) and evaluates h4ckf0r0day/obscura v0.2.7 locally inside
    .test-artifacts/obscura/bin/, runs Phases 1-5, read-only Phase 6 Antigravity readiness
    checks, and Phases 7 & 9 resource/reliability reporting into an isolated timestamped folder.
    Compatible with Windows PowerShell 5.1 under Set-StrictMode -Version Latest.
#>
[CmdletBinding()]
param(
    [string]$OutputDir = "",
    [string]$BinDir = "",
    [int]$MaxDurationSeconds = 900,
    [switch]$ForceReinstall,
    [switch]$SmokeTest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

# ---------------------------------------------------------------------------
# Constants & Paths
# ---------------------------------------------------------------------------
$Script:ObscuraVersion = "v0.2.7"
$Script:ObscuraZipUrl = "https://github.com/h4ckf0r0day/obscura/releases/download/v0.2.7/obscura-x86_64-windows.zip"
$Script:ObscuraExpectedSha256 = "be983b663552e11faf8c1e07696578bad622dbeb48afb9f59036032ca8e97fb3"
$Script:ObscuraPluginRepoUrl = "https://github.com/epicsagas/obscura-plugin"
$Script:ObscuraPluginZipUrl = "https://github.com/epicsagas/obscura-plugin/archive/refs/heads/main.zip"
$Script:ObscuraPluginRawBase = "https://raw.githubusercontent.com/epicsagas/obscura-plugin/main"

$Script:RepoRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$Script:StartTimeUtc = (Get-Date).ToUniversalTime()
$Script:RunId = $Script:StartTimeUtc.ToString("yyyyMMdd_HHmmssZ")

function Resolve-FsPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    try {
        return [System.IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path))
    } catch {
        return [System.IO.Path]::GetFullPath($Path)
    }
}

if ([string]::IsNullOrWhiteSpace($BinDir)) {
    $BinDir = Join-Path $Script:RepoRoot ".test-artifacts\obscura\bin"
} else {
    $BinDir = Resolve-FsPath -Path $BinDir
}
if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $Script:RepoRoot (".test-artifacts\obscura\" + $Script:RunId)
} else {
    $OutputDir = Resolve-FsPath -Path $OutputDir
}
if ($MaxDurationSeconds -lt 30) {
    $MaxDurationSeconds = 30
}

$Script:TestsDir = Join-Path $OutputDir "tests"
$Script:StdoutLogPath = Join-Path $OutputDir "stdout.log"
$Script:StderrLogPath = Join-Path $OutputDir "stderr.log"
$Script:InstallLogPath = Join-Path $OutputDir "install.log"
$Script:SummaryJsonPath = Join-Path $OutputDir "summary.json"
$Script:ReportMdPath = Join-Path $OutputDir "REPORT.md"

$Script:FinalizeReserveSeconds = if ($MaxDurationSeconds -le 120) { [int][Math]::Floor($MaxDurationSeconds * 0.2) } else { 30 }
$Script:DeadlineUtc = $Script:StartTimeUtc.AddSeconds($MaxDurationSeconds)
$Script:GlobalTimedOut = $false
$Script:CimAvailable = $true

$Script:ActivePids = New-Object System.Collections.Generic.HashSet[int]
$Script:PerTargetMetrics = New-Object System.Collections.ArrayList
$Script:BrowserProcessFailures = New-Object System.Collections.ArrayList
$Script:JsRenderingFailures = New-Object System.Collections.ArrayList
$Script:ScrapingFailures = New-Object System.Collections.ArrayList
$Script:MissingRuntimeComponents = New-Object System.Collections.ArrayList

# Ensure directories exist immediately
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
New-Item -ItemType Directory -Path $Script:TestsDir -Force | Out-Null
New-Item -ItemType Directory -Path $BinDir -Force | Out-Null

# ---------------------------------------------------------------------------
# Compiled C# Helper for Deadlock-Free Async Process I/O & Win32 Process Tree
# ---------------------------------------------------------------------------
$CSharpHelper = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public class ObscuraAsyncProcess : IDisposable
{
    private readonly Process _proc;
    private readonly StringBuilder _stdout = new StringBuilder();
    private readonly StringBuilder _stderr = new StringBuilder();
    private readonly object _outLock = new object();
    private readonly object _errLock = new object();
    private readonly ManualResetEvent _outDone = new ManualResetEvent(false);
    private readonly ManualResetEvent _errDone = new ManualResetEvent(false);

    public ObscuraAsyncProcess(string fileName, string arguments, string workingDirectory)
    {
        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = fileName;
        psi.Arguments = arguments ?? "";
        psi.WorkingDirectory = string.IsNullOrEmpty(workingDirectory) ? Environment.CurrentDirectory : workingDirectory;
        psi.UseShellExecute = false;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.CreateNoWindow = true;
        psi.StandardOutputEncoding = Encoding.UTF8;
        psi.StandardErrorEncoding = Encoding.UTF8;

        _proc = new Process();
        _proc.StartInfo = psi;
        _proc.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == null)
            {
                _outDone.Set();
            }
            else
            {
                lock (_outLock)
                {
                    if (_stdout.Length > 0) _stdout.Append('\n');
                    _stdout.Append(e.Data);
                }
            }
        };
        _proc.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == null)
            {
                _errDone.Set();
            }
            else
            {
                lock (_errLock)
                {
                    if (_stderr.Length > 0) _stderr.Append('\n');
                    _stderr.Append(e.Data);
                }
            }
        };
        _proc.Start();
        _proc.BeginOutputReadLine();
        _proc.BeginErrorReadLine();
    }

    public int Id { get { return _proc.Id; } }
    public bool HasExited { get { return _proc.HasExited; } }
    public int ExitCode { get { return _proc.ExitCode; } }

    public void WaitForExitDrain(int timeoutMs)
    {
        bool exited = _proc.WaitForExit(timeoutMs);
        int drainMs = exited ? Math.Min(Math.Max(timeoutMs, 200), 500) : 200;
        Stopwatch sw = Stopwatch.StartNew();
        if (!_outDone.WaitOne(drainMs))
        {
            try { _proc.CancelOutputRead(); } catch { }
        }
        int remainingErr = Math.Max(50, drainMs - (int)sw.ElapsedMilliseconds);
        if (!_errDone.WaitOne(remainingErr))
        {
            try { _proc.CancelErrorRead(); } catch { }
        }
    }

    public string GetStdout()
    {
        lock (_outLock) { return _stdout.ToString(); }
    }

    public string GetStderr()
    {
        lock (_errLock) { return _stderr.ToString(); }
    }

    public void Dispose()
    {
        try { _proc.CancelOutputRead(); } catch { }
        try { _proc.CancelErrorRead(); } catch { }
        try { _proc.Dispose(); } catch { }
        try { _outDone.Close(); } catch { }
        try { _errDone.Close(); } catch { }
    }
}

public static class ObscuraWin32ProcessTree
{
    private const uint TH32CS_SNAPPROCESS = 0x00000002;

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    private struct PROCESSENTRY32
    {
        public uint dwSize;
        public uint cntUsage;
        public uint th32ProcessID;
        public IntPtr th32DefaultHeapID;
        public uint th32ModuleID;
        public uint cntThreads;
        public uint th32ParentProcessID;
        public int pcPriClassBase;
        public uint dwFlags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
        public string szExeFile;
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr CreateToolhelp32Snapshot(uint dwFlags, uint th32ProcessID);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    private static extern bool Process32First(IntPtr hSnapshot, ref PROCESSENTRY32 lppe);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    private static extern bool Process32Next(IntPtr hSnapshot, ref PROCESSENTRY32 lppe);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr hObject);

    public static int[] GetDescendantPids(int rootPid)
    {
        Dictionary<int, List<int>> children = new Dictionary<int, List<int>>();
        IntPtr snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if (snap == IntPtr.Zero || snap == new IntPtr(-1))
        {
            return new int[0];
        }
        try
        {
            PROCESSENTRY32 pe = new PROCESSENTRY32();
            pe.dwSize = (uint)Marshal.SizeOf(typeof(PROCESSENTRY32));
            if (Process32First(snap, ref pe))
            {
                do
                {
                    int pid = (int)pe.th32ProcessID;
                    int ppid = (int)pe.th32ParentProcessID;
                    if (!children.ContainsKey(ppid))
                    {
                        children[ppid] = new List<int>();
                    }
                    children[ppid].Add(pid);
                } while (Process32Next(snap, ref pe));
            }
        }
        finally
        {
            CloseHandle(snap);
        }

        List<int> result = new List<int>();
        Queue<int> queue = new Queue<int>();
        HashSet<int> visited = new HashSet<int>();
        visited.Add(rootPid);
        queue.Enqueue(rootPid);
        while (queue.Count > 0)
        {
            int curr = queue.Dequeue();
            List<int> kids;
            if (children.TryGetValue(curr, out kids))
            {
                foreach (int kid in kids)
                {
                    if (visited.Add(kid))
                    {
                        result.Add(kid);
                        queue.Enqueue(kid);
                    }
                }
            }
        }
        return result.ToArray();
    }
}
'@

if (-not ("ObscuraAsyncProcess" -as [type])) {
    Add-Type -TypeDefinition $CSharpHelper -Language CSharp
}

# ---------------------------------------------------------------------------
# Logging & Utility Helpers
# ---------------------------------------------------------------------------
function Write-Utf8File {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Content
    )
    $resolvedPath = Resolve-FsPath -Path $Path
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($resolvedPath, $Content, $utf8NoBom)
}

function Append-LogLine {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Message
    )
    $resolvedPath = Resolve-FsPath -Path $Path
    $ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $line = "[$ts] $Message`r`n"
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::AppendAllText($resolvedPath, $line, $utf8NoBom)
}

function Log-Out {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Message)
    Append-LogLine -Path $Script:StdoutLogPath -Message $Message
}

function Log-Err {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Message)
    Append-LogLine -Path $Script:StderrLogPath -Message $Message
}

function Log-Install {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Message)
    Append-LogLine -Path $Script:InstallLogPath -Message $Message
    Log-Out -Message ("[INSTALL] " + $Message)
}

function Get-TruncatedText {
    param(
        [AllowEmptyString()][string]$Text,
        [int]$MaxChars = 500
    )
    if ([string]::IsNullOrEmpty($Text)) { return "" }
    $normalized = ($Text -replace "\r?\n", " ") -replace "\s+", " "
    $normalized = $normalized.Trim()
    if ($normalized.Length -le $MaxChars) { return $normalized }
    return $normalized.Substring(0, $MaxChars) + "..."
}

function Test-HasProperty {
    param(
        [AllowNull()]$Obj,
        [Parameter(Mandatory = $true)][string]$PropertyName
    )
    if ($null -eq $Obj) { return $false }
    if ($Obj -is [System.Collections.IDictionary]) { return $Obj.Contains($PropertyName) }
    return ($Obj.PSObject.Properties.Match($PropertyName).Count -gt 0)
}

function Get-RemainingBudgetSeconds {
    $now = (Get-Date).ToUniversalTime()
    $rem = [int][Math]::Floor(($Script:DeadlineUtc - $now).TotalSeconds) - $Script:FinalizeReserveSeconds
    return $rem
}

function Test-GlobalWatchdogExpired {
    if ($Script:GlobalTimedOut) { return $true }
    if ((Get-RemainingBudgetSeconds) -le 0) {
        $Script:GlobalTimedOut = $true
        Log-Err "Global watchdog limit reached (MaxDurationSeconds=$MaxDurationSeconds, Reserve=${Script:FinalizeReserveSeconds}s). Flushing results."
        return $true
    }
    return $false
}

function Format-Win32Arg {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Arg)
    if ($Arg.Length -eq 0) { return '""' }
    if ($Arg -notmatch '[\s"]') { return $Arg }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('"')
    $bsCount = 0
    for ($i = 0; $i -lt $Arg.Length; $i++) {
        $ch = $Arg[$i]
        if ($ch -eq '\') {
            $bsCount++
        } elseif ($ch -eq '"') {
            [void]$sb.Append(('\' * ($bsCount * 2 + 1)) + '"')
            $bsCount = 0
        } else {
            if ($bsCount -gt 0) {
                [void]$sb.Append('\' * $bsCount)
                $bsCount = 0
            }
            [void]$sb.Append($ch)
        }
    }
    if ($bsCount -gt 0) {
        [void]$sb.Append('\' * ($bsCount * 2))
    }
    [void]$sb.Append('"')
    return $sb.ToString()
}

function Join-Win32Args {
    param([string[]]$ArgArray)
    if ($null -eq $ArgArray -or @($ArgArray).Count -eq 0) { return "" }
    $quoted = New-Object System.Collections.ArrayList
    foreach ($a in $ArgArray) {
        [void]$quoted.Add((Format-Win32Arg -Arg $a))
    }
    return ($quoted -join " ")
}

function Get-ProcessTreePids {
    param([Parameter(Mandatory = $true)][int]$RootPid)
    $desc = New-Object System.Collections.Generic.List[int]
    if ($Script:CimAvailable) {
        try {
            $procs = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)
            $byParent = @{}
            foreach ($p in $procs) {
                $ppid = [int]$p.ParentProcessId
                $pidVal = [int]$p.ProcessId
                if (-not $byParent.ContainsKey($ppid)) {
                    $byParent[$ppid] = New-Object System.Collections.Generic.List[int]
                }
                $byParent[$ppid].Add($pidVal)
            }
            $queue = New-Object System.Collections.Generic.Queue[int]
            $visited = New-Object System.Collections.Generic.HashSet[int]
            [void]$visited.Add($RootPid)
            $queue.Enqueue($RootPid)
            while ($queue.Count -gt 0) {
                $curr = $queue.Dequeue()
                if ($byParent.ContainsKey($curr)) {
                    foreach ($kid in $byParent[$curr]) {
                        if ($visited.Add($kid)) {
                            $desc.Add($kid)
                            $queue.Enqueue($kid)
                        }
                    }
                }
            }
            return [int[]]$desc.ToArray()
        } catch {
            $Script:CimAvailable = $false
            Log-Err ("CIM Win32_Process unavailable, switching to Win32 Toolhelp32 fallback: " + $_.Exception.Message)
        }
    }
    try {
        $win32Kids = [ObscuraWin32ProcessTree]::GetDescendantPids($RootPid)
        return [int[]]$win32Kids
    } catch {
        return [int[]]@()
    }
}

function Measure-ProcessTreeWorkingSetBytes {
    param(
        [Parameter(Mandatory = $true)][int]$RootPid,
        [System.Collections.Generic.HashSet[int]]$SeenDescendants = $null
    )
    $totalBytes = [int64]0
    $sampledAny = $false
    $pids = New-Object System.Collections.Generic.List[int]
    $pids.Add($RootPid)
    $desc = @(Get-ProcessTreePids -RootPid $RootPid)
    foreach ($d in $desc) {
        if ($null -ne $d) {
            $dInt = [int]$d
            $pids.Add($dInt)
            if ($null -ne $SeenDescendants) { [void]$SeenDescendants.Add($dInt) }
        }
    }

    foreach ($procId in $pids) {
        try {
            $p = [System.Diagnostics.Process]::GetProcessById($procId)
            if ($null -ne $p -and -not $p.HasExited) {
                $ws = [int64]$p.WorkingSet64
                if ($ws -gt 0) {
                    $totalBytes += $ws
                    $sampledAny = $true
                }
            }
        } catch {
            # Process may have exited between enumeration and measurement
        }
    }
    if ($sampledAny) { return $totalBytes }
    return $null
}

function Stop-ProcessTree {
    param(
        [Parameter(Mandatory = $true)][int]$RootPid,
        [switch]$SkipRoot,
        [datetime]$NotBeforeTime = [datetime]::MinValue
    )
    $desc = @(Get-ProcessTreePids -RootPid $RootPid)
    # Kill descendants bottom-up (reverse BFS order)
    for ($i = $desc.Count - 1; $i -ge 0; $i--) {
        $childId = [int]$desc[$i]
        try {
            if ($NotBeforeTime -ne [datetime]::MinValue) {
                $gp = Get-Process -Id $childId -ErrorAction SilentlyContinue
                if ($null -eq $gp) { continue }
                try {
                    if ($gp.StartTime -lt $NotBeforeTime) { continue }
                } catch { }
            }
            Stop-Process -Id $childId -Force -ErrorAction SilentlyContinue
        } catch { }
    }
    if (-not $SkipRoot) {
        try {
            Stop-Process -Id $RootPid -Force -ErrorAction SilentlyContinue
        } catch { }
    }
}

function Stop-AllRemainingObscuraBinProcesses {
    param([string]$TargetBinDir)
    foreach ($trackedPid in @($Script:ActivePids)) {
        Stop-ProcessTree -RootPid $trackedPid
        [void]$Script:ActivePids.Remove($trackedPid)
    }
    $resolvedBin = Resolve-FsPath -Path $TargetBinDir
    $normBin = $resolvedBin.TrimEnd('\').ToLowerInvariant() + '\'
    try {
        $candidates = @(Get-Process -Name "obscura", "obscura-worker" -ErrorAction SilentlyContinue)
        foreach ($proc in $candidates) {
            try {
                $exePath = $proc.Path
                if (-not [string]::IsNullOrWhiteSpace($exePath)) {
                    if ($exePath.ToLowerInvariant().StartsWith($normBin)) {
                        Stop-ProcessTree -RootPid $proc.Id
                    }
                }
            } catch { }
        }
    } catch { }
}

# ---------------------------------------------------------------------------
# PS 5.1 Safe Subprocess Runner
# ---------------------------------------------------------------------------
function Invoke-TrackedProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [string]$WorkingDirectory = $Script:RepoRoot,
        [int]$TimeoutSeconds = 60,
        [string]$Label = "process"
    )

    $remBudget = Get-RemainingBudgetSeconds
    if ($remBudget -le 0) {
        $Script:GlobalTimedOut = $true
        return [ordered]@{
            label                  = $Label
            executable             = $FilePath
            arguments              = (Join-Win32Args -ArgArray $ArgumentList)
            exit_code              = -1
            timed_out              = $true
            duration_ms            = 0
            stdout                 = ""
            stderr                 = "Global watchdog budget exhausted before launch."
            peak_memory_mb         = "unavailable"
            memory_sampling_status = "unavailable"
            memory_samples         = 0
            launch_error           = "Global watchdog budget exhausted"
        }
    }

    $effectiveTimeoutSec = [Math]::Min($TimeoutSeconds, [Math]::Max(5, $remBudget))
    $argString = Join-Win32Args -ArgArray $ArgumentList
    Log-Out ("RUN [$Label] timeout=${effectiveTimeoutSec}s: `"$FilePath`" $argString")

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $launchStartLocal = (Get-Date).AddSeconds(-2)
    $seenDescendants = New-Object System.Collections.Generic.HashSet[int]
    $procHandle = $null
    $timedOut = $false
    $peakBytes = [int64]0
    $sampleCount = 0
    $launchError = $null
    $exitCode = -1
    $stdoutText = ""
    $stderrText = ""

    try {
        $procHandle = New-Object ObscuraAsyncProcess($FilePath, $argString, $WorkingDirectory)
        $childPid = $procHandle.Id
        [void]$Script:ActivePids.Add($childPid)

        while (-not $procHandle.HasExited) {
            $ws = Measure-ProcessTreeWorkingSetBytes -RootPid $childPid -SeenDescendants $seenDescendants
            if ($null -ne $ws -and $ws -gt 0) {
                $sampleCount++
                if ($ws -gt $peakBytes) { $peakBytes = $ws }
            }

            if ($sw.Elapsed.TotalSeconds -ge $effectiveTimeoutSec) {
                $timedOut = $true
                if ($effectiveTimeoutSec -lt $TimeoutSeconds -or (Get-RemainingBudgetSeconds) -le 0) {
                    $Script:GlobalTimedOut = $true
                }
                Log-Err ("TIMEOUT [$Label] after $($sw.Elapsed.TotalSeconds.ToString('F1'))s (limit=${effectiveTimeoutSec}s); terminating PID $childPid tree.")
                Stop-ProcessTree -RootPid $childPid
                break
            }

            Start-Sleep -Milliseconds 250
        }

        if (-not $timedOut) {
            $procHandle.WaitForExitDrain(3000)
            $exitCode = $procHandle.ExitCode
        } else {
            $procHandle.WaitForExitDrain(1000)
            $exitCode = -1
        }

        $stdoutText = $procHandle.GetStdout()
        $stderrText = $procHandle.GetStderr()
    } catch {
        $launchError = $_.Exception.Message
        Log-Err ("LAUNCH_ERROR [$Label]: $launchError")
    } finally {
        $sw.Stop()
        if ($null -ne $procHandle) {
            try {
                if ($procHandle.Id -gt 0) {
                    if (-not $procHandle.HasExited) {
                        Stop-ProcessTree -RootPid $procHandle.Id
                    } else {
                        Stop-ProcessTree -RootPid $procHandle.Id -SkipRoot -NotBeforeTime $launchStartLocal
                    }
                    foreach ($seenPid in @($seenDescendants)) {
                        Stop-ProcessTree -RootPid $seenPid -NotBeforeTime $launchStartLocal
                    }
                    [void]$Script:ActivePids.Remove($procHandle.Id)
                }
            } catch { }
            $procHandle.Dispose()
        }
    }

    $durationMs = [int64]$sw.ElapsedMilliseconds
    $peakMb = if ($sampleCount -gt 0 -and $peakBytes -gt 0) { [Math]::Round($peakBytes / 1MB, 2) } else { "unavailable" }
    $memStatus = if ($sampleCount -gt 0 -and $peakBytes -gt 0) { "sampled" } else { "unavailable" }

    if (-not [string]::IsNullOrWhiteSpace($stdoutText)) {
        Log-Out ("STDOUT [$Label] (len=$($stdoutText.Length)): " + (Get-TruncatedText -Text $stdoutText -MaxChars 400))
    }
    if (-not [string]::IsNullOrWhiteSpace($stderrText)) {
        Log-Err ("STDERR [$Label] (exit=$exitCode): " + (Get-TruncatedText -Text $stderrText -MaxChars 400))
    }
    Log-Out ("DONE [$Label] exit=$exitCode timed_out=$timedOut duration_ms=$durationMs peak_memory_mb=$peakMb")

    [void]$Script:PerTargetMetrics.Add([ordered]@{
        label                  = $Label
        duration_ms            = $durationMs
        exit_code              = $exitCode
        timed_out              = $timedOut
        peak_memory_mb         = $peakMb
        memory_sampling_status = $memStatus
        memory_samples         = $sampleCount
    })

    return [ordered]@{
        label                  = $Label
        executable             = $FilePath
        arguments              = $argString
        exit_code              = $exitCode
        timed_out              = $timedOut
        duration_ms            = $durationMs
        stdout                 = $stdoutText
        stderr                 = $stderrText
        peak_memory_mb         = $peakMb
        memory_sampling_status = $memStatus
        memory_samples         = $sampleCount
        launch_error           = $launchError
    }
}

# ---------------------------------------------------------------------------
# Non-Admin Obscura Installer
# ---------------------------------------------------------------------------
function Ensure-ObscuraInstalled {
    $obscuraExe = Join-Path $BinDir "obscura.exe"
    $workerExe = Join-Path $BinDir "obscura-worker.exe"
    $shaVerified = $false
    $installError = $null

    $needInstall = $ForceReinstall -or (-not (Test-Path -LiteralPath $obscuraExe)) -or (-not (Test-Path -LiteralPath $workerExe))
    if (-not $needInstall) {
        $exeHash = (Get-FileHash -LiteralPath $obscuraExe -Algorithm SHA256).Hash.ToLowerInvariant()
        $workerHash = (Get-FileHash -LiteralPath $workerExe -Algorithm SHA256).Hash.ToLowerInvariant()
        $dllCount = @(Get-ChildItem -LiteralPath $BinDir -Filter "*.dll" -File -ErrorAction SilentlyContinue).Count
        Log-Install "Found existing obscura.exe (sha256=$exeHash) and obscura-worker.exe (sha256=$workerHash) in $BinDir with $dllCount bundled DLL(s) (skipping download; release archive SHA256 not re-verified)."
        return [ordered]@{
            installed                 = $true
            downloaded                = $false
            sha256_verified           = $false
            obscura_exe               = $obscuraExe
            obscura_worker_exe        = $workerExe
            obscura_exe_sha256        = $exeHash
            obscura_worker_exe_sha256 = $workerHash
            bundled_dll_count         = $dllCount
            error                     = $null
        }
    }

    $guid = [Guid]::NewGuid().ToString("N")
    $tempZip = Join-Path $env:TEMP ("obscura_x86_64_windows_" + $guid + ".zip")
    $tempStage = Join-Path $env:TEMP ("obscura_stage_" + $guid)

    try {
        Log-Install "Downloading Obscura $($Script:ObscuraVersion) from $($Script:ObscuraZipUrl)..."
        $downloadedOk = $false
        $curlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
        if ($null -ne $curlCmd) {
            $dlRes = Invoke-TrackedProcess -FilePath $curlCmd.Source -ArgumentList @("-fsSL", "-L", "--max-time", "120", "-o", $tempZip, $Script:ObscuraZipUrl) -TimeoutSeconds 130 -Label "install_download_curl"
            if ($dlRes.exit_code -eq 0 -and (Test-Path -LiteralPath $tempZip)) {
                $downloadedOk = $true
            } else {
                Log-Install ("curl.exe download failed (exit=$($dlRes.exit_code)); attempting Invoke-WebRequest fallback.")
            }
        }

        if (-not $downloadedOk) {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $Script:ObscuraZipUrl -OutFile $tempZip -UseBasicParsing -TimeoutSec 120
            if (Test-Path -LiteralPath $tempZip) {
                $downloadedOk = $true
            }
        }

        if (-not $downloadedOk) {
            throw "Failed to download Obscura release archive from $($Script:ObscuraZipUrl)."
        }

        $actualHash = (Get-FileHash -LiteralPath $tempZip -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $Script:ObscuraExpectedSha256) {
            throw "SHA256 mismatch! Expected $($Script:ObscuraExpectedSha256), got $actualHash"
        }
        $shaVerified = $true
        Log-Install "SHA256 verified: $actualHash"

        New-Item -ItemType Directory -Path $tempStage -Force | Out-Null
        Expand-Archive -LiteralPath $tempZip -DestinationPath $tempStage -Force

        # Copy executables and bundled MSVC DLLs side-by-side into $BinDir
        $extractedFiles = @(Get-ChildItem -LiteralPath $tempStage -Recurse -File)
        foreach ($f in $extractedFiles) {
            $ext = $f.Extension.ToLowerInvariant()
            $nameLower = $f.Name.ToLowerInvariant()
            if ($nameLower -eq "obscura.exe" -or $nameLower -eq "obscura-worker.exe" -or $ext -eq ".dll") {
                Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $BinDir $f.Name) -Force
            }
        }

        if (-not (Test-Path -LiteralPath $obscuraExe) -or -not (Test-Path -LiteralPath $workerExe)) {
            throw "Extraction completed but obscura.exe or obscura-worker.exe is missing in $BinDir."
        }
        Log-Install "Extracted Obscura binaries and bundled DLLs to $BinDir."
    } catch {
        $installError = $_.Exception.Message
        Log-Err ("INSTALL_ERROR: $installError")
        Log-Install ("INSTALL_ERROR: $installError")
    } finally {
        if (Test-Path -LiteralPath $tempZip) {
            Remove-Item -LiteralPath $tempZip -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path -LiteralPath $tempStage) {
            Remove-Item -LiteralPath $tempStage -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    $installedOk = (Test-Path -LiteralPath $obscuraExe) -and (Test-Path -LiteralPath $workerExe)
    $exeHashOut = if (Test-Path -LiteralPath $obscuraExe) { (Get-FileHash -LiteralPath $obscuraExe -Algorithm SHA256).Hash.ToLowerInvariant() } else { "" }
    $workerHashOut = if (Test-Path -LiteralPath $workerExe) { (Get-FileHash -LiteralPath $workerExe -Algorithm SHA256).Hash.ToLowerInvariant() } else { "" }
    $dllCountOut = @(Get-ChildItem -LiteralPath $BinDir -Filter "*.dll" -File -ErrorAction SilentlyContinue).Count

    return [ordered]@{
        installed                 = $installedOk
        downloaded                = $true
        sha256_verified           = $shaVerified
        obscura_exe               = $obscuraExe
        obscura_worker_exe        = $workerExe
        obscura_exe_sha256        = $exeHashOut
        obscura_worker_exe_sha256 = $workerHashOut
        bundled_dll_count         = $dllCountOut
        error                     = $installError
    }
}

# ---------------------------------------------------------------------------
# Phase Implementations
# ---------------------------------------------------------------------------
function Invoke-Phase1BrowserEngine {
    param([string]$ObscuraExe, [bool]$IsSmoke)

    $verRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("--version") -TimeoutSeconds 30 -Label "phase1_version"
    $helpRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("--help") -TimeoutSeconds 30 -Label "phase1_help"
    $fetchHelpRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", "--help") -TimeoutSeconds 30 -Label "phase1_fetch_help"
    $scrapeHelpRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("scrape", "--help") -TimeoutSeconds 30 -Label "phase1_scrape_help"

    $capText = @(
        "=== obscura --version (exit $($verRes.exit_code)) ===",
        $verRes.stdout,
        "",
        "=== obscura --help (exit $($helpRes.exit_code)) ===",
        $helpRes.stdout,
        "",
        "=== obscura fetch --help (exit $($fetchHelpRes.exit_code)) ===",
        $fetchHelpRes.stdout,
        "",
        "=== obscura scrape --help (exit $($scrapeHelpRes.exit_code)) ===",
        $scrapeHelpRes.stdout
    ) -join "`r`n"
    Write-Utf8File -Path (Join-Path $Script:TestsDir "cli_capabilities.txt") -Content $capText

    $targetUrl = if ($IsSmoke) {
        "data:text/html,<title>Example Domain</title><h1>Example Domain</h1><p>Smoke baseline page.</p>"
    } else {
        "https://example.com"
    }

    $htmlRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $targetUrl, "--quiet", "--dump", "html") -TimeoutSeconds 60 -Label "phase1_fetch_html"
    $titleRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $targetUrl, "--quiet", "--eval", "document.title") -TimeoutSeconds 60 -Label "phase1_fetch_title"

    $dllErrorPattern = "(?i)(vcruntime|msvcp|dll.*not found|0xc0000135|-1073741515|side-by-side)"
    $hasRuntimeErr = ($verRes.stderr -match $dllErrorPattern) -or ($htmlRes.stderr -match $dllErrorPattern) -or ($verRes.exit_code -eq -1073741515) -or ($htmlRes.exit_code -eq -1073741515)
    if ($hasRuntimeErr) {
        [void]$Script:MissingRuntimeComponents.Add("Potential MSVC/Windows DLL error detected in Phase 1 stderr/exit_code.")
    }

    $titleTrimmed = $titleRes.stdout.Trim()
    $titleOk = ($titleRes.exit_code -eq 0) -and ($titleTrimmed -eq "Example Domain" -or $titleTrimmed -match "Example Domain")
    $htmlOk = ($htmlRes.exit_code -eq 0) -and ($htmlRes.stdout.Length -gt 20)

    $status = "FAIL"
    if ($verRes.exit_code -eq 0 -and $helpRes.exit_code -eq 0 -and $htmlOk -and $titleOk -and (-not $hasRuntimeErr)) {
        $status = "PASS"
    } elseif ($verRes.exit_code -eq 0 -and ($htmlOk -or $titleOk) -and (-not $hasRuntimeErr)) {
        $status = "PARTIAL PASS"
    }

    if ($status -eq "FAIL") {
        [void]$Script:BrowserProcessFailures.Add("Phase 1 failed (version_exit=$($verRes.exit_code), html_exit=$($htmlRes.exit_code), title_exit=$($titleRes.exit_code)).")
    }

    $result = [ordered]@{
        status            = $status
        obscura_version   = $verRes.stdout.Trim()
        target_url        = $targetUrl
        version_exit_code = $verRes.exit_code
        help_exit_code    = $helpRes.exit_code
        fetch_html_exit   = $htmlRes.exit_code
        fetch_html_length = $htmlRes.stdout.Length
        fetch_title_exit  = $titleRes.exit_code
        extracted_title   = $titleTrimmed
        runtime_error     = $hasRuntimeErr
        duration_ms       = ($htmlRes.duration_ms + $titleRes.duration_ms)
        exit_code         = $htmlRes.exit_code
        peak_memory_mb    = $htmlRes.peak_memory_mb
        details           = "version='$($verRes.stdout.Trim())', title='$titleTrimmed', html_len=$($htmlRes.stdout.Length), runtime_err=$hasRuntimeErr"
    }

    Write-Utf8File -Path (Join-Path $Script:TestsDir "phase1_browser_engine.json") -Content ($result | ConvertTo-Json -Depth 6)
    return $result
}

function Invoke-Phase2JsRendering {
    param([string]$ObscuraExe, [bool]$IsSmoke)

    $localDataUrl = "data:text/html,<div id='app'></div><script>document.getElementById('app').textContent='HYDRATED_OK';</script>"
    $localRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $localDataUrl, "--quiet", "--dump", "text") -TimeoutSeconds 60 -Label "phase2_local_js"
    $localHydrated = ($localRes.exit_code -eq 0) -and ($localRes.stdout -match "HYDRATED_OK")

    $publicUrl = $null
    $staticQuotesAbsent = $false
    $renderedTextOk = $false
    $quoteCount = 0
    $evalOk = $false
    $pubTextRes = $null
    $pubEvalRes = $null

    if ($IsSmoke) {
        $publicUrl = "data:text/html,<ul id='list'></ul><script>for(var i=0;i<3;i++){var li=document.createElement('li');li.className='quote';li.textContent='SmokeQuote_'+i;document.getElementById('list').appendChild(li);}</script>"
        $staticQuotesAbsent = $true
        $pubTextRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $publicUrl, "--quiet", "--dump", "text") -TimeoutSeconds 60 -Label "phase2_smoke_js_text"
        $pubEvalRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $publicUrl, "--quiet", "--eval", "document.querySelectorAll('.quote').length") -TimeoutSeconds 60 -Label "phase2_smoke_js_eval"
        $renderedTextOk = ($pubTextRes.exit_code -eq 0) -and ($pubTextRes.stdout -match "SmokeQuote_0") -and ($pubTextRes.stdout -match "SmokeQuote_2")
        if ($pubEvalRes.exit_code -eq 0 -and ([int]::TryParse($pubEvalRes.stdout.Trim(), [ref]$quoteCount))) {
            $evalOk = ($quoteCount -eq 3)
        }
    } else {
        $publicUrl = "https://quotes.toscrape.com/js/"
        $curlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
        $staticHtml = ""
        if ($null -ne $curlCmd) {
            $staticRes = Invoke-TrackedProcess -FilePath $curlCmd.Source -ArgumentList @("-fsSL", "--max-time", "25", $publicUrl) -TimeoutSeconds 30 -Label "phase2_static_curl"
            if ($staticRes.exit_code -eq 0) {
                $staticHtml = $staticRes.stdout
                $staticQuotesAbsent = ($staticHtml -notmatch "Albert Einstein")
            }
        }
        $pubTextRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $publicUrl, "--quiet", "--dump", "text") -TimeoutSeconds 75 -Label "phase2_quotes_text"
        $pubEvalRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $publicUrl, "--quiet", "--eval", "document.querySelectorAll('.quote').length") -TimeoutSeconds 75 -Label "phase2_quotes_eval"

        $renderedTextOk = ($pubTextRes.exit_code -eq 0) -and ($pubTextRes.stdout.Length -gt 50) -and ($pubTextRes.stdout -match "Einstein|quote|inspirational|world")
        if ($pubEvalRes.exit_code -eq 0 -and ([int]::TryParse($pubEvalRes.stdout.Trim(), [ref]$quoteCount))) {
            $evalOk = ($quoteCount -gt 0)
        }
    }

    $status = "FAIL"
    if ($localHydrated -and $renderedTextOk -and $evalOk) {
        $status = "PASS"
    } elseif ($localHydrated -or $renderedTextOk -or $evalOk) {
        $status = "PARTIAL PASS"
    }

    if ($status -ne "PASS") {
        [void]$Script:JsRenderingFailures.Add("Phase 2 status=$status (local=$localHydrated, text=$renderedTextOk, eval=$evalOk, count=$quoteCount).")
    }

    $result = [ordered]@{
        status                = $status
        local_hydrated        = $localHydrated
        public_or_smoke_url   = $publicUrl
        static_quotes_absent  = $staticQuotesAbsent
        rendered_text_ok      = $renderedTextOk
        rendered_text_preview = (Get-TruncatedText -Text $pubTextRes.stdout -MaxChars 300)
        eval_quote_count      = $quoteCount
        eval_ok               = $evalOk
        duration_ms           = ($localRes.duration_ms + $pubTextRes.duration_ms + $pubEvalRes.duration_ms)
        exit_code             = $pubTextRes.exit_code
        peak_memory_mb        = $pubTextRes.peak_memory_mb
        details               = "local_hydrated=$localHydrated, rendered_text_ok=$renderedTextOk, eval_quote_count=$quoteCount, static_quotes_absent=$staticQuotesAbsent"
    }

    Write-Utf8File -Path (Join-Path $Script:TestsDir "phase2_js_rendering.json") -Content ($result | ConvertTo-Json -Depth 6)
    return $result
}

function Parse-ObscuraLinksOutput {
    param([AllowEmptyString()][string]$RawOutput, [int]$SampleLimit = 25)
    $lines = @($RawOutput -split "\r?\n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    $total = 0
    $validHttp = 0
    $domains = New-Object System.Collections.Generic.HashSet[string]
    $samples = New-Object System.Collections.ArrayList

    foreach ($line in $lines) {
        $parts = $line -split "`t", 2
        $url = $parts[0].Trim()
        $text = if ($parts.Count -gt 1) { $parts[1].Trim() } else { "" }
        if ([string]::IsNullOrWhiteSpace($url)) { continue }
        $total++
        if ($url -match "^https?://") {
            $validHttp++
            try {
                $uri = New-Object System.Uri($url)
                if (-not [string]::IsNullOrWhiteSpace($uri.Host)) {
                    [void]$domains.Add($uri.Host.ToLowerInvariant())
                }
            } catch { }
        }
        if ($samples.Count -lt $SampleLimit) {
            [void]$samples.Add([ordered]@{ url = $url; text = (Get-TruncatedText -Text $text -MaxChars 120) })
        }
    }

    return [ordered]@{
        total_links      = $total
        valid_http_links = $validHttp
        distinct_domains = $domains.Count
        sample_links     = @($samples.ToArray())
    }
}

function Invoke-Phase3LinkExtraction {
    param([string]$ObscuraExe, [bool]$IsSmoke)

    $targetUrl = if ($IsSmoke) {
        "data:text/html,<a href='https://example.com/one'>One</a><a href='https://example.org/two'>Two</a><a href='https://news.ycombinator.com/item?id=1'>HN</a>"
    } else {
        "https://news.ycombinator.com/"
    }

    $res = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $targetUrl, "--quiet", "--dump", "links") -TimeoutSeconds 75 -Label "phase3_dump_links"
    $parsed = Parse-ObscuraLinksOutput -RawOutput $res.stdout -SampleLimit 25

    $status = "FAIL"
    if ($res.exit_code -eq 0 -and $parsed.valid_http_links -gt 0 -and $parsed.distinct_domains -ge 2) {
        $status = "PASS"
    } elseif ($res.exit_code -eq 0 -and $parsed.total_links -gt 0) {
        $status = "PARTIAL PASS"
    }

    if ($status -eq "FAIL") {
        [void]$Script:ScrapingFailures.Add("Phase 3 link extraction failed (exit=$($res.exit_code), total=$($parsed.total_links)).")
    }

    $result = [ordered]@{
        status           = $status
        target_url       = $targetUrl
        link_count       = $parsed.total_links
        valid_http_links = $parsed.valid_http_links
        distinct_domains = $parsed.distinct_domains
        sample_links     = $parsed.sample_links
        duration_ms      = $res.duration_ms
        exit_code        = $res.exit_code
        peak_memory_mb   = $res.peak_memory_mb
        details          = "total=$($parsed.total_links), valid_http=$($parsed.valid_http_links), distinct_domains=$($parsed.distinct_domains)"
    }

    Write-Utf8File -Path (Join-Path $Script:TestsDir "phase3_links.json") -Content ($result | ConvertTo-Json -Depth 6)
    return $result
}

function Invoke-Phase4ParallelScraping {
    param([string]$ObscuraExe, [bool]$IsSmoke)

    $singleUrl = if ($IsSmoke) { "data:text/html,<title>SmokeSingle</title>" } else { "https://news.ycombinator.com/" }
    $multiUrls = if ($IsSmoke) {
        @("data:text/html,<title>SmokeA</title>", "data:text/html,<title>SmokeB</title>", "https://nonexistent.obscura-poc-invalid.test/")
    } else {
        @("https://news.ycombinator.com/", "https://example.com", "https://nonexistent.obscura-poc-invalid.test/")
    }

    # 1. Single-target exact CLI command check
    $singleRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("scrape", $singleUrl, "--concurrency", "2", "--quiet", "--format", "json") -TimeoutSeconds 90 -Label "phase4_scrape_single"
    $singleJsonOk = $false
    $singleParsed = $null
    try {
        if (-not [string]::IsNullOrWhiteSpace($singleRes.stdout)) {
            $singleParsed = $singleRes.stdout | ConvertFrom-Json
            if ($null -ne $singleParsed -and (Test-HasProperty -Obj $singleParsed -PropertyName "results")) {
                $singleItems = @(if ($null -ne $singleParsed.results) { $singleParsed.results })
                if ($singleItems.Count -gt 0) {
                    $r0 = $singleItems[0]
                    $hasErr = ($null -ne $r0) -and (Test-HasProperty -Obj $r0 -PropertyName "error") -and (-not [string]::IsNullOrWhiteSpace([string]$r0.error))
                    if ($null -ne $r0 -and (-not $hasErr) -and (Test-HasProperty -Obj $r0 -PropertyName "url")) {
                        $singleJsonOk = $true
                    }
                }
            }
        }
    } catch { }

    # 2. Multi-URL with deliberate failing URL (strictly --concurrency 2, positional args)
    $multiArgs = @("scrape") + $multiUrls + @("--concurrency", "2", "--quiet", "--format", "json")
    $multiRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList $multiArgs -TimeoutSeconds 120 -Label "phase4_scrape_multi"
    $multiJsonOk = $false
    $accessibleOk = $false
    $failedIsolated = $false
    $multiParsed = $null
    $parseErr = $null

    try {
        if (-not [string]::IsNullOrWhiteSpace($multiRes.stdout)) {
            $multiParsed = $multiRes.stdout | ConvertFrom-Json
            if ($null -ne $multiParsed -and (Test-HasProperty -Obj $multiParsed -PropertyName "results")) {
                $items = @(if ($null -ne $multiParsed.results) { $multiParsed.results })
                $multiJsonOk = ($items.Count -eq 3)
                if ($multiJsonOk) {
                    $byUrl = @{}
                    foreach ($it in $items) {
                        if ($null -ne $it -and (Test-HasProperty -Obj $it -PropertyName "url") -and (-not [string]::IsNullOrWhiteSpace([string]$it.url))) {
                            $byUrl[[string]$it.url] = $it
                        }
                    }
                    $r0 = if ($byUrl.ContainsKey($multiUrls[0])) { $byUrl[$multiUrls[0]] } else { $null }
                    $r1 = if ($byUrl.ContainsKey($multiUrls[1])) { $byUrl[$multiUrls[1]] } else { $null }
                    $r2 = if ($byUrl.ContainsKey($multiUrls[2])) { $byUrl[$multiUrls[2]] } else { $null }

                    $r0HasErr = ($null -ne $r0) -and (Test-HasProperty -Obj $r0 -PropertyName "error") -and (-not [string]::IsNullOrWhiteSpace([string]$r0.error))
                    $r1HasErr = ($null -ne $r1) -and (Test-HasProperty -Obj $r1 -PropertyName "error") -and (-not [string]::IsNullOrWhiteSpace([string]$r1.error))
                    $item0Ok = ($null -ne $r0) -and (-not $r0HasErr) -and (Test-HasProperty -Obj $r0 -PropertyName "title")
                    $item1Ok = ($null -ne $r1) -and (-not $r1HasErr) -and (Test-HasProperty -Obj $r1 -PropertyName "title")
                    $item2Isolated = ($null -ne $r2) -and (Test-HasProperty -Obj $r2 -PropertyName "error") -and (-not [string]::IsNullOrWhiteSpace([string]$r2.error))
                    $accessibleOk = ($item0Ok -and $item1Ok)
                    $failedIsolated = $item2Isolated
                }
            }
        }
    } catch {
        $parseErr = $_.Exception.Message
    }

    $status = "FAIL"
    if ($singleRes.exit_code -eq 0 -and $multiRes.exit_code -eq 0 -and $singleJsonOk -and $multiJsonOk -and $accessibleOk -and $failedIsolated) {
        $status = "PASS"
    } elseif ($multiJsonOk -and ($accessibleOk -or $singleJsonOk)) {
        $status = "PARTIAL PASS"
    }

    if ($status -ne "PASS") {
        [void]$Script:ScrapingFailures.Add("Phase 4 parallel scraping status=$status (singleJson=$singleJsonOk, multiJson=$multiJsonOk, accessible=$accessibleOk, isolated=$failedIsolated).")
    }

    $result = [ordered]@{
        status               = $status
        concurrency          = 2
        single_check_ok      = $singleJsonOk
        valid_json           = ($singleJsonOk -and $multiJsonOk)
        accessible_pages_ok  = $accessibleOk
        failed_page_isolated = $failedIsolated
        parse_error          = $parseErr
        single_duration_ms   = $singleRes.duration_ms
        multi_duration_ms    = $multiRes.duration_ms
        duration_ms          = ($singleRes.duration_ms + $multiRes.duration_ms)
        exit_code            = $multiRes.exit_code
        peak_memory_mb       = $multiRes.peak_memory_mb
        single_result        = $singleParsed
        multi_result         = $multiParsed
    }

    Write-Utf8File -Path (Join-Path $Script:TestsDir "phase4_parallel_scrape.json") -Content ($result | ConvertTo-Json -Depth 8)
    return $result
}

function Invoke-Phase5RealWebsites {
    param([string]$ObscuraExe, [bool]$IsSmoke)

    $targets = @(
        [ordered]@{ slug = "devpost";    url = "https://devpost.com/hackathons" },
        [ordered]@{ slug = "unstop";     url = "https://unstop.com/hackathons" },
        [ordered]@{ slug = "hack2skill"; url = "https://hack2skill.com/" },
        [ordered]@{ slug = "mlh";        url = "https://mlh.io/seasons/2026/events" }
    )

    $results = New-Object System.Collections.ArrayList
    $explicitRestrictionRegex = "(?i)(403 Forbidden|Access Denied|Error 403|429 Too Many Requests|Just a moment|Checking your browser|cf-browser-verification|verify you are human|Attention Required|502 Bad Gateway|503 Service Unavailable|504 Gateway)"
    $genericChallengeRegex = "(?i)\b(Cloudflare|CAPTCHA)\b"
    $eventRegex = "(?i)\b(hackathon|hackathons|challenge|challenges|register|registration|deadline|prize|prizes|submission|event|events)\b"
    $spaMarkerRegex = '(?i)(__NEXT_DATA__|id="root"|id="__next"|id="app"|ng-version|enable JavaScript|Please enable JS)'

    for ($idx = 0; $idx -lt $targets.Count; $idx++) {
        $t = $targets[$idx]
        if ($IsSmoke) {
            $entry = [ordered]@{
                slug                 = $t.slug
                url                  = $t.url
                status               = "SKIPPED_SMOKE_TEST"
                website_limitation   = $false
                restriction_reason   = $null
                js_needed            = "unknown"
                event_content_found  = $false
                event_keyword_count  = 0
                title                = ""
                text_length          = 0
                text_preview         = ""
                link_count           = 0
                sample_links         = @()
                duration_ms          = 0
                exit_code            = 0
                peak_memory_mb       = "unavailable"
                errors               = @("Skipped external opportunity target in -SmokeTest mode.")
            }
            Write-Utf8File -Path (Join-Path $Script:TestsDir ("phase5_" + $t.slug + ".json")) -Content ($entry | ConvertTo-Json -Depth 6)
            [void]$results.Add($entry)
            continue
        }

        if (Test-GlobalWatchdogExpired) {
            $entry = [ordered]@{
                slug                 = $t.slug
                url                  = $t.url
                status               = "SKIPPED_WATCHDOG"
                website_limitation   = $false
                restriction_reason   = $null
                js_needed            = "unknown"
                event_content_found  = $false
                event_keyword_count  = 0
                title                = ""
                text_length          = 0
                text_preview         = ""
                link_count           = 0
                sample_links         = @()
                duration_ms          = 0
                exit_code            = -1
                peak_memory_mb       = "unavailable"
                errors               = @("Skipped due to global 15-minute watchdog limit.")
            }
            Write-Utf8File -Path (Join-Path $Script:TestsDir ("phase5_" + $t.slug + ".json")) -Content ($entry | ConvertTo-Json -Depth 6)
            [void]$results.Add($entry)
            continue
        }

        if ($idx -gt 0) {
            Start-Sleep -Seconds 3
        }

        $titleRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $t.url, "--quiet", "--eval", "document.title") -TimeoutSeconds 45 -Label ("phase5_" + $t.slug + "_title")
        Start-Sleep -Milliseconds 500
        $textRes  = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $t.url, "--quiet", "--dump", "text") -TimeoutSeconds 45 -Label ("phase5_" + $t.slug + "_text")
        Start-Sleep -Milliseconds 500
        $linksRes = Invoke-TrackedProcess -FilePath $ObscuraExe -ArgumentList @("fetch", $t.url, "--quiet", "--dump", "links") -TimeoutSeconds 45 -Label ("phase5_" + $t.slug + "_links")
        Start-Sleep -Milliseconds 500

        # Baseline curl check to assess static vs JS rendering need and HTTP status
        $curlHttpCode = ""
        $staticBody = ""
        $staticPlainText = ""
        $staticSpaShell = $false
        $staticEventsFound = $false
        $curlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
        if ($null -ne $curlCmd) {
            $curlRes = Invoke-TrackedProcess -FilePath $curlCmd.Source -ArgumentList @("-sSL", "--max-time", "18", "-w", "`n__HTTP_CODE__:%{http_code}", $t.url) -TimeoutSeconds 22 -Label ("phase5_" + $t.slug + "_curl_baseline")
            if ($curlRes.stdout -match "__HTTP_CODE__:(\d{3})\s*$") {
                $curlHttpCode = $Matches[1]
            }
            $staticBody = $curlRes.stdout -replace "__HTTP_CODE__:\d{3}\s*$", ""
            $staticNoScripts = [regex]::Replace($staticBody, "(?is)<(script|style|noscript)\b[^>]*>.*?</\1>", " ")
            $staticPlainText = ([regex]::Replace($staticNoScripts, "<[^>]+>", " ") -replace "\s+", " ").Trim()
            $staticSpaShell = ($staticBody -match $spaMarkerRegex)
            $staticEventsFound = ($staticPlainText -match $eventRegex)
        }

        $parsedLinks = Parse-ObscuraLinksOutput -RawOutput $linksRes.stdout -SampleLimit 15
        $pageTitle = $titleRes.stdout.Trim()
        $pageText = $textRes.stdout
        $combinedStderr = "$($titleRes.stderr)`n$($textRes.stderr)`n$($linksRes.stderr)"
        $eventInspect = "$pageTitle`n$pageText"
        $restrictionInspect = "$pageTitle`n$pageText`n$combinedStderr"

        $kwMatches = [regex]::Matches($eventInspect, $eventRegex)
        $kwCount = $kwMatches.Count
        $eventsFound = ($kwCount -gt 0)
        $obscuraGotEvents = ($textRes.exit_code -eq 0 -and $eventsFound -and $pageText.Length -gt 100)

        $restrictionHit = $null
        if ($restrictionInspect -match $explicitRestrictionRegex) {
            $restrictionHit = "Page challenge/restriction matched: '$($Matches[1])'"
        } elseif ((-not $eventsFound) -and ($pageText.Length -lt 1000) -and ($restrictionInspect -match $genericChallengeRegex)) {
            $restrictionHit = "Page challenge/restriction matched: '$($Matches[1])'"
        } elseif (($curlHttpCode -match "^(403|429|5\d\d)$") -and (-not $obscuraGotEvents)) {
            $restrictionHit = "Baseline HTTP status $curlHttpCode"
        }

        $isWebsiteLimitation = ($null -ne $restrictionHit)
        $jsNeeded = $false
        if ($staticBody.Length -eq 0 -or ($curlHttpCode -match "^(403|429|5\d\d)$")) {
            if ($obscuraGotEvents) {
                $jsNeeded = "unknown"
            }
        } elseif ($staticPlainText.Length -lt 200 -and $pageText.Length -gt 400) {
            $jsNeeded = $true
        } elseif ((-not $staticEventsFound) -and $eventsFound -and ($pageText.Length -gt ($staticPlainText.Length * 1.5))) {
            $jsNeeded = $true
        } elseif ($staticSpaShell -and ($staticPlainText.Length -lt 300 -or (-not $staticEventsFound -and $eventsFound))) {
            $jsNeeded = $true
        }

        $errs = New-Object System.Collections.ArrayList
        if ($textRes.exit_code -ne 0) { [void]$errs.Add("fetch text exit=$($textRes.exit_code): $(Get-TruncatedText -Text $textRes.stderr -MaxChars 200)") }
        if ($titleRes.exit_code -ne 0) { [void]$errs.Add("fetch title exit=$($titleRes.exit_code): $(Get-TruncatedText -Text $titleRes.stderr -MaxChars 200)") }
        if ($linksRes.exit_code -ne 0) { [void]$errs.Add("fetch links exit=$($linksRes.exit_code): $(Get-TruncatedText -Text $linksRes.stderr -MaxChars 200)") }
        if ($linksRes.timed_out) { [void]$errs.Add("fetch links timed out") }
        if ($isWebsiteLimitation) { [void]$errs.Add("Website-specific limitation (NOT Obscura engine failure): $restrictionHit") }

        $siteStatus = "ERROR"
        if ($textRes.timed_out -or $titleRes.timed_out) {
            $siteStatus = "TIMEOUT"
        } elseif ($isWebsiteLimitation) {
            $siteStatus = "BLOCKED_OR_RESTRICTED"
        } elseif ($obscuraGotEvents) {
            $siteStatus = "ACCESSIBLE_WITH_EVENTS"
        } elseif ($textRes.exit_code -eq 0 -and ($pageText.Length -gt 0 -or $parsedLinks.total_links -gt 0)) {
            $siteStatus = "ACCESSIBLE_LIMITED"
        }

        $peakVals = @($titleRes.peak_memory_mb, $textRes.peak_memory_mb, $linksRes.peak_memory_mb) | Where-Object { $_ -is [double] -or $_ -is [int] }
        $sitePeakMb = if (@($peakVals).Count -gt 0) { (@($peakVals) | Measure-Object -Maximum).Maximum } else { "unavailable" }

        $entry = [ordered]@{
            slug                 = $t.slug
            url                  = $t.url
            status               = $siteStatus
            website_limitation   = $isWebsiteLimitation
            restriction_reason   = $restrictionHit
            baseline_http_code   = $curlHttpCode
            js_needed            = $jsNeeded
            event_content_found  = $eventsFound
            event_keyword_count  = $kwCount
            title                = $pageTitle
            text_length          = $pageText.Length
            text_preview         = (Get-TruncatedText -Text $pageText -MaxChars 500)
            link_count           = $parsedLinks.total_links
            sample_links         = $parsedLinks.sample_links
            duration_ms          = ($titleRes.duration_ms + $textRes.duration_ms + $linksRes.duration_ms)
            exit_code            = $textRes.exit_code
            peak_memory_mb       = $sitePeakMb
            errors               = @($errs.ToArray())
        }

        Write-Utf8File -Path (Join-Path $Script:TestsDir ("phase5_" + $t.slug + ".json")) -Content ($entry | ConvertTo-Json -Depth 6)
        [void]$results.Add($entry)
    }

    return ,@($results.ToArray())
}

function Invoke-Phase6AntigravityReadiness {
    param([bool]$IsSmoke)

    $agyCmd = Get-Command agy -ErrorAction SilentlyContinue
    $agyFound = ($null -ne $agyCmd)
    $agyPath = if ($agyFound) { $agyCmd.Source } else { "" }
    $agyPluginHelpOk = $false
    $agyPluginHelpExit = -1

    if ($agyFound) {
        $helpRes = Invoke-TrackedProcess -FilePath $agyPath -ArgumentList @("plugin", "--help") -TimeoutSeconds 45 -Label "phase6_agy_plugin_help"
        $agyPluginHelpExit = $helpRes.exit_code
        $agyPluginHelpOk = ($helpRes.exit_code -eq 0) -and (("$($helpRes.stdout)`n$($helpRes.stderr)") -match "validate|install|list")
    }

    $hasRootPluginJson = $null
    $readmeHasAntigravityDocs = $null
    $validateExit = -1
    $validateSummary = $null
    $status = "NOT VERIFIED"
    $note = ""

    if ($IsSmoke) {
        $note = "Remote epicsagas/obscura-plugin GitHub checks skipped in -SmokeTest mode; local agy check ran read-only (agy_found=$agyFound, plugin_help_ok=$agyPluginHelpOk)."
    } else {
        $curlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
        if ($null -ne $curlCmd) {
            $pjRes = Invoke-TrackedProcess -FilePath $curlCmd.Source -ArgumentList @("-fsSL", "--max-time", "20", ($Script:ObscuraPluginRawBase + "/plugin.json")) -TimeoutSeconds 25 -Label "phase6_fetch_plugin_json"
            if ($pjRes.exit_code -eq 0 -and -not [string]::IsNullOrWhiteSpace($pjRes.stdout)) {
                try {
                    $pjObj = $pjRes.stdout | ConvertFrom-Json
                    $hasRootPluginJson = ($null -ne $pjObj -and (Test-HasProperty -Obj $pjObj -PropertyName "name"))
                } catch {
                    $hasRootPluginJson = $false
                }
            }
            $rmRes = Invoke-TrackedProcess -FilePath $curlCmd.Source -ArgumentList @("-fsSL", "--max-time", "20", ($Script:ObscuraPluginRawBase + "/README.md")) -TimeoutSeconds 25 -Label "phase6_fetch_readme"
            if ($rmRes.exit_code -eq 0) {
                $readmeHasAntigravityDocs = ($rmRes.stdout -match "(?i)agy plugin install|Antigravity")
            }
        }

        if ($agyFound) {
            $valRes = Invoke-TrackedProcess -FilePath $agyPath -ArgumentList @("plugin", "validate", $Script:ObscuraPluginZipUrl, "--json") -TimeoutSeconds 90 -Label "phase6_agy_plugin_validate"
            $validateExit = $valRes.exit_code
            $validateSummary = Get-TruncatedText -Text ($valRes.stdout + " " + $valRes.stderr) -MaxChars 600
        }

        if (-not $agyFound -or -not $agyPluginHelpOk) {
            $status = "BLOCKED"
            $note = "Local agy CLI or 'agy plugin --help' is unavailable."
        } elseif ($validateExit -eq 0 -and $hasRootPluginJson -and $readmeHasAntigravityDocs) {
            $status = "READY FOR SEPARATE INTEGRATION TEST"
            $note = "Read-only checks passed: root plugin.json present, README documents Antigravity install, agy plugin validate exited 0."
        } elseif ($validateExit -gt 0) {
            $status = "BLOCKED"
            $note = "agy plugin validate exited $validateExit on obscura-plugin archive (e.g., hooks.json incompatibility)."
        } else {
            $status = "NOT VERIFIED"
            $note = "Could not complete remote GitHub / agy plugin validate inspection."
        }
    }

    $result = [ordered]@{
        status                       = $status
        reported_separately          = $true
        agy_found                    = $agyFound
        agy_path                     = $agyPath
        agy_plugin_help_ok           = $agyPluginHelpOk
        agy_plugin_help_exit         = $agyPluginHelpExit
        has_root_plugin_json         = $hasRootPluginJson
        readme_documents_antigravity = $readmeHasAntigravityDocs
        agy_plugin_validate_exit     = $validateExit
        agy_plugin_validate_summary  = $validateSummary
        note                         = $note
    }

    Write-Utf8File -Path (Join-Path $Script:TestsDir "phase6_antigravity_readiness.json") -Content ($result | ConvertTo-Json -Depth 6)
    return $result
}

function Compute-Recommendation {
    param($PhaseA, $PhaseB, $PhaseC, $PhaseD, [object[]]$PhaseE, [bool]$IsSmoke)

    $coreStatuses = @($PhaseA.status, $PhaseB.status, $PhaseC.status, $PhaseD.status)
    $coreFailCount = @($coreStatuses | Where-Object { $_ -eq "FAIL" }).Count
    $coreAllPass = (@($coreStatuses | Where-Object { $_ -eq "PASS" }).Count -eq 4)

    $accessibleEventsCount = @($PhaseE | Where-Object { $_.status -eq "ACCESSIBLE_WITH_EVENTS" }).Count
    $blockedCount = @($PhaseE | Where-Object { $_.status -eq "BLOCKED_OR_RESTRICTED" }).Count

    $choice = "2"
    $label = "2. Use Obscura for simple pages and Playwright as the primary browser"
    $rationale = ""

    if ($PhaseA.status -eq "FAIL" -or $PhaseD.status -eq "FAIL" -or $coreFailCount -ge 2) {
        $choice = "3"
        $label = "3. Reject Obscura for this project"
        $rationale = "Core capabilities failed (A=$($PhaseA.status), B=$($PhaseB.status), C=$($PhaseC.status), D=$($PhaseD.status))."
    } elseif (-not $IsSmoke -and $coreAllPass -and $accessibleEventsCount -ge 3 -and $blockedCount -eq 0) {
        $choice = "1"
        $label = "1. Use Obscura as our primary research browser"
        $rationale = "All 4 core phases passed and $accessibleEventsCount/4 real opportunity sites yielded event content without restrictions."
    } else {
        $choice = "2"
        $label = "2. Use Obscura for simple pages and Playwright as the primary browser"
        if ($IsSmoke) {
            $rationale = "PROVISIONAL (-SmokeTest): Core phases evaluated locally (A=$($PhaseA.status), B=$($PhaseB.status), C=$($PhaseC.status), D=$($PhaseD.status)); real opportunity websites were skipped."
        } else {
            $rationale = "Core phases A=$($PhaseA.status), B=$($PhaseB.status), C=$($PhaseC.status), D=$($PhaseD.status); real sites: $accessibleEventsCount/4 ACCESSIBLE_WITH_EVENTS, $blockedCount/4 BLOCKED_OR_RESTRICTED."
        }
    }

    return [ordered]@{
        choice    = $choice
        label     = $label
        rationale = $rationale
        evidence  = [ordered]@{
            core_statuses               = $coreStatuses
            accessible_with_events_cnt  = $accessibleEventsCount
            blocked_or_restricted_cnt   = $blockedCount
            smoke_test                  = $IsSmoke
        }
    }
}

function Write-FinalArtifacts {
    param($InstallInfo, $PhaseA, $PhaseB, $PhaseC, $PhaseD, [object[]]$PhaseE, $PhaseF, $PhaseG)

    $finishedUtc = (Get-Date).ToUniversalTime()
    $totalDurationSec = [Math]::Round(($finishedUtc - $Script:StartTimeUtc).TotalSeconds, 2)

    $summaryObj = [ordered]@{
        run_metadata = [ordered]@{
            run_id                  = $Script:RunId
            smoke_test              = [bool]$SmokeTest
            started_utc             = $Script:StartTimeUtc.ToString("yyyy-MM-ddTHH:mm:ssZ")
            finished_utc            = $finishedUtc.ToString("yyyy-MM-ddTHH:mm:ssZ")
            total_duration_seconds  = $totalDurationSec
            watchdog_limit_seconds  = $MaxDurationSeconds
            timed_out               = $Script:GlobalTimedOut
            powershell_version      = $PSVersionTable.PSVersion.ToString()
            obscura_version         = if ((Test-HasProperty -Obj $PhaseA -PropertyName "obscura_version") -and (-not [string]::IsNullOrWhiteSpace([string]$PhaseA.obscura_version))) { $PhaseA.obscura_version } else { $Script:ObscuraVersion }
            obscura_bin_dir         = $BinDir
            output_dir              = $OutputDir
            installer_sha256_ok     = $InstallInfo.sha256_verified
            installer_error         = $InstallInfo.error
        }
        sections = [ordered]@{
            A_browser_engine          = $PhaseA
            B_js_rendering            = $PhaseB
            C_link_extraction         = $PhaseC
            D_parallel_scraping       = $PhaseD
            E_real_websites           = @($PhaseE)
            F_antigravity_integration = $PhaseF
            G_recommendation          = $PhaseG
        }
        reliability_and_resources = [ordered]@{
            missing_runtime_components    = @($Script:MissingRuntimeComponents.ToArray())
            browser_process_failures      = @($Script:BrowserProcessFailures.ToArray())
            js_rendering_failures         = @($Script:JsRenderingFailures.ToArray())
            scraping_failures             = @($Script:ScrapingFailures.ToArray())
            parallel_reliability          = [ordered]@{
                status               = $PhaseD.status
                concurrency          = 2
                valid_json           = $PhaseD.valid_json
                failed_page_isolated = $PhaseD.failed_page_isolated
            }
            per_target_timings_and_memory = @($Script:PerTargetMetrics.ToArray())
        }
    }

    Write-Utf8File -Path $Script:SummaryJsonPath -Content ($summaryObj | ConvertTo-Json -Depth 10)

    # Build REPORT.md
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.AppendLine("# Obscura Browser Engine Windows POC Report")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("- **Run ID**: ``$($Script:RunId)``")
    [void]$sb.AppendLine("- **SmokeTest Mode**: ``$($SmokeTest.IsPresent)``")
    [void]$sb.AppendLine("- **Started (UTC)**: ``$($summaryObj.run_metadata.started_utc)``")
    [void]$sb.AppendLine("- **Finished (UTC)**: ``$($summaryObj.run_metadata.finished_utc)``")
    [void]$sb.AppendLine("- **Total Duration**: ``${totalDurationSec}s`` (Watchdog limit: ``${MaxDurationSeconds}s``, Timed Out: ``$($Script:GlobalTimedOut)``)")
    [void]$sb.AppendLine("- **Obscura Version**: ``$($summaryObj.run_metadata.obscura_version)`` (``$BinDir``)")
    [void]$sb.AppendLine("- **PowerShell Version**: ``$($summaryObj.run_metadata.powershell_version)``")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## Core Evaluation Results (Phases 1-4)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("| Section | Capability | Status | Duration (ms) | Exit Code | Peak Memory (MB) | Details |")
    [void]$sb.AppendLine("|---------|------------|--------|---------------|-----------|------------------|---------|")
    [void]$sb.AppendLine("| A | Browser Engine | **$($PhaseA.status)** | $($PhaseA.duration_ms) | $($PhaseA.exit_code) | $($PhaseA.peak_memory_mb) | $($PhaseA.details) |")
    [void]$sb.AppendLine("| B | JavaScript Rendering | **$($PhaseB.status)** | $($PhaseB.duration_ms) | $($PhaseB.exit_code) | $($PhaseB.peak_memory_mb) | $($PhaseB.details) |")
    [void]$sb.AppendLine("| C | Link Extraction | **$($PhaseC.status)** | $($PhaseC.duration_ms) | $($PhaseC.exit_code) | $($PhaseC.peak_memory_mb) | $($PhaseC.details) |")
    [void]$sb.AppendLine("| D | Parallel Scraping (concurrency=2) | **$($PhaseD.status)** | $($PhaseD.duration_ms) | $($PhaseD.exit_code) | $($PhaseD.peak_memory_mb) | valid_json=$($PhaseD.valid_json), accessible_ok=$($PhaseD.accessible_pages_ok), isolated=$($PhaseD.failed_page_isolated) |")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## E. Real Opportunity Websites (Phase 5 - Independent Results)")
    [void]$sb.AppendLine("")
    foreach ($site in $PhaseE) {
        [void]$sb.AppendLine("### $($site.slug) — ``$($site.url)``")
        [void]$sb.AppendLine("- **Status**: ``$($site.status)``")
        [void]$sb.AppendLine("- **Website-Specific Limitation**: ``$($site.website_limitation)`` ($($site.restriction_reason))")
        [void]$sb.AppendLine("- **Title**: $($site.title)")
        [void]$sb.AppendLine("- **JS Rendering Needed**: ``$($site.js_needed)``")
        [void]$sb.AppendLine("- **Event Content Found**: ``$($site.event_content_found)`` (keyword matches: $($site.event_keyword_count))")
        [void]$sb.AppendLine("- **Links Extracted**: $($site.link_count) | **Text Length**: $($site.text_length)")
        [void]$sb.AppendLine("- **Duration / Exit / Peak Memory**: $($site.duration_ms)ms / $($site.exit_code) / $($site.peak_memory_mb) MB")
        if (@($site.errors).Count -gt 0) {
            [void]$sb.AppendLine("- **Notes/Errors**: $(@($site.errors) -join '; ')")
        }
        [void]$sb.AppendLine("")
    }
    [void]$sb.AppendLine("## F. Antigravity Integration Readiness (Phase 6 - Reported Separately)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("- **Status**: **$($PhaseF.status)**")
    [void]$sb.AppendLine("- **Local ``agy`` CLI Found**: ``$($PhaseF.agy_found)`` (``$($PhaseF.agy_path)``)")
    [void]$sb.AppendLine("- **``agy plugin --help`` OK**: ``$($PhaseF.agy_plugin_help_ok)`` (exit $($PhaseF.agy_plugin_help_exit))")
    [void]$sb.AppendLine("- **Root ``plugin.json`` Present**: ``$($PhaseF.has_root_plugin_json)``")
    [void]$sb.AppendLine("- **README Documents Antigravity**: ``$($PhaseF.readme_documents_antigravity)``")
    [void]$sb.AppendLine("- **``agy plugin validate`` Exit**: ``$($PhaseF.agy_plugin_validate_exit)``")
    [void]$sb.AppendLine("- **Note**: $($PhaseF.note)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## G. Final Recommendation")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("- **Decision**: **$($PhaseG.label)**")
    [void]$sb.AppendLine("- **Rationale**: $($PhaseG.rationale)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## Resource & Reliability Observations (Phase 7)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("- **Missing Runtime Components**: $(if (@($Script:MissingRuntimeComponents).Count -gt 0) { @($Script:MissingRuntimeComponents) -join '; ' } else { 'None' })")
    [void]$sb.AppendLine("- **Browser Process Failures**: $(if (@($Script:BrowserProcessFailures).Count -gt 0) { @($Script:BrowserProcessFailures) -join '; ' } else { 'None' })")
    [void]$sb.AppendLine("- **JS Rendering Failures**: $(if (@($Script:JsRenderingFailures).Count -gt 0) { @($Script:JsRenderingFailures) -join '; ' } else { 'None' })")
    [void]$sb.AppendLine("- **Scraping Failures**: $(if (@($Script:ScrapingFailures).Count -gt 0) { @($Script:ScrapingFailures) -join '; ' } else { 'None' })")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("### Per-Invocation Timings & Sampled Memory")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("| Invocation | Duration (ms) | Exit Code | Timed Out | Peak Memory (MB) | Sampling Status |")
    [void]$sb.AppendLine("|------------|---------------|-----------|-----------|------------------|-----------------|")
    foreach ($m in $Script:PerTargetMetrics) {
        [void]$sb.AppendLine("| $($m.label) | $($m.duration_ms) | $($m.exit_code) | $($m.timed_out) | $($m.peak_memory_mb) | $($m.memory_sampling_status) |")
    }
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## Output Artifacts")
    [void]$sb.AppendLine("- ``$($Script:SummaryJsonPath)``")
    [void]$sb.AppendLine("- ``$($Script:ReportMdPath)``")
    [void]$sb.AppendLine("- ``$($Script:StdoutLogPath)``")
    [void]$sb.AppendLine("- ``$($Script:StderrLogPath)``")
    [void]$sb.AppendLine("- ``$($Script:TestsDir)``")

    Write-Utf8File -Path $Script:ReportMdPath -Content $sb.ToString()
}

# ---------------------------------------------------------------------------
# Main Execution with Guaranteed Cleanup
# ---------------------------------------------------------------------------
$installInfo = [ordered]@{ installed = $false; downloaded = $false; sha256_verified = $false; obscura_exe = ""; obscura_worker_exe = ""; error = $null }
$phaseA = [ordered]@{ status = "FAIL"; duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; details = "Not executed" }
$phaseB = [ordered]@{ status = "FAIL"; duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; details = "Not executed" }
$phaseC = [ordered]@{ status = "FAIL"; link_count = 0; sample_links = @(); duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; details = "Not executed" }
$phaseD = [ordered]@{ status = "FAIL"; concurrency = 2; valid_json = $false; accessible_pages_ok = $false; failed_page_isolated = $false; duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable" }
$phaseE = @(
    [ordered]@{ slug = "devpost"; url = "https://devpost.com/hackathons"; status = "NOT_RUN"; website_limitation = $false; restriction_reason = $null; js_needed = "unknown"; event_content_found = $false; event_keyword_count = 0; title = ""; text_length = 0; text_preview = ""; link_count = 0; sample_links = @(); duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; errors = @() },
    [ordered]@{ slug = "unstop"; url = "https://unstop.com/hackathons"; status = "NOT_RUN"; website_limitation = $false; restriction_reason = $null; js_needed = "unknown"; event_content_found = $false; event_keyword_count = 0; title = ""; text_length = 0; text_preview = ""; link_count = 0; sample_links = @(); duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; errors = @() },
    [ordered]@{ slug = "hack2skill"; url = "https://hack2skill.com/"; status = "NOT_RUN"; website_limitation = $false; restriction_reason = $null; js_needed = "unknown"; event_content_found = $false; event_keyword_count = 0; title = ""; text_length = 0; text_preview = ""; link_count = 0; sample_links = @(); duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; errors = @() },
    [ordered]@{ slug = "mlh"; url = "https://mlh.io/seasons/2026/events"; status = "NOT_RUN"; website_limitation = $false; restriction_reason = $null; js_needed = "unknown"; event_content_found = $false; event_keyword_count = 0; title = ""; text_length = 0; text_preview = ""; link_count = 0; sample_links = @(); duration_ms = 0; exit_code = -1; peak_memory_mb = "unavailable"; errors = @() }
)
$phaseF = [ordered]@{ status = "NOT VERIFIED"; reported_separately = $true; agy_found = $false; agy_path = ""; agy_plugin_help_ok = $false; agy_plugin_help_exit = -1; has_root_plugin_json = $null; readme_documents_antigravity = $null; agy_plugin_validate_exit = -1; agy_plugin_validate_summary = $null; note = "Not executed" }

try {
    Log-Out "Starting Obscura POC runner (RunId=$($Script:RunId), SmokeTest=$($SmokeTest.IsPresent), MaxDurationSeconds=$MaxDurationSeconds)"
    Log-Out "OutputDir=$OutputDir | BinDir=$BinDir"

    $installInfo = Ensure-ObscuraInstalled
    if (-not $installInfo.installed) {
        [void]$Script:MissingRuntimeComponents.Add("Obscura installation failed: $($installInfo.error)")
        [void]$Script:BrowserProcessFailures.Add("Cannot run Phases 1-5 because obscura.exe / obscura-worker.exe failed to install.")
    } else {
        # Scope PATH update exclusively to this runner process
        $env:PATH = "$BinDir;$env:PATH"
        $obscuraExe = $installInfo.obscura_exe

        if (-not (Test-GlobalWatchdogExpired)) { $phaseA = Invoke-Phase1BrowserEngine -ObscuraExe $obscuraExe -IsSmoke ([bool]$SmokeTest) }
        if (-not (Test-GlobalWatchdogExpired)) { $phaseB = Invoke-Phase2JsRendering -ObscuraExe $obscuraExe -IsSmoke ([bool]$SmokeTest) }
        if (-not (Test-GlobalWatchdogExpired)) { $phaseC = Invoke-Phase3LinkExtraction -ObscuraExe $obscuraExe -IsSmoke ([bool]$SmokeTest) }
        if (-not (Test-GlobalWatchdogExpired)) { $phaseD = Invoke-Phase4ParallelScraping -ObscuraExe $obscuraExe -IsSmoke ([bool]$SmokeTest) }
        if (-not (Test-GlobalWatchdogExpired)) { $phaseE = Invoke-Phase5RealWebsites -ObscuraExe $obscuraExe -IsSmoke ([bool]$SmokeTest) }
    }

    if (-not (Test-GlobalWatchdogExpired)) {
        $phaseF = Invoke-Phase6AntigravityReadiness -IsSmoke ([bool]$SmokeTest)
    }
} catch {
    Log-Err ("UNHANDLED_RUNNER_ERROR: " + $_.Exception.Message)
} finally {
    Stop-AllRemainingObscuraBinProcesses -TargetBinDir $BinDir
    $phaseG = Compute-Recommendation -PhaseA $phaseA -PhaseB $phaseB -PhaseC $phaseC -PhaseD $phaseD -PhaseE $phaseE -IsSmoke ([bool]$SmokeTest)
    Write-FinalArtifacts -InstallInfo $installInfo -PhaseA $phaseA -PhaseB $phaseB -PhaseC $phaseC -PhaseD $phaseD -PhaseE $phaseE -PhaseF $phaseF -PhaseG $phaseG
    Log-Out "Completed Obscura POC runner. Summary written to $($Script:SummaryJsonPath)"
}
