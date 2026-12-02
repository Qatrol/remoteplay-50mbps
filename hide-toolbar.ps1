# Hides the PS Remote Play "StreamingToolBar" overlay that pops up on every mouse move.
# Runs in the background and keeps it hidden while the client is open.
# Stop with Ctrl+C or by closing the window / killing the process.

Add-Type @'
using System;
using System.Text;
using System.Runtime.InteropServices;

public class StreamingToolbar {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int max);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int cmd);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);

    public static IntPtr Find(uint targetPid) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((hWnd, lParam) => {
            uint pid;
            GetWindowThreadProcessId(hWnd, out pid);
            if (pid == targetPid) {
                var title = new StringBuilder(256);
                GetWindowText(hWnd, title, 256);
                if (title.ToString() == "StreamingToolBar") { found = hWnd; return false; }
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
'@

$deadline = (Get-Date).AddHours(12)
while ((Get-Date) -lt $deadline) {
    $client = Get-Process RemotePlay -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($client) {
        $hwnd = [StreamingToolbar]::Find([uint32]$client.Id)
        if ($hwnd -ne [IntPtr]::Zero -and [StreamingToolbar]::IsWindowVisible($hwnd)) {
            [StreamingToolbar]::ShowWindow($hwnd, 0) | Out-Null
        }
    }
    Start-Sleep -Milliseconds 60
}
