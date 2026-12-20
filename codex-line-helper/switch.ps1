param(
    [ValidateRange(1,4)][int]$Target,
    [string]$AppDirectory,
    [string]$Expected,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ProfileWindow {
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hwnd,int cmd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hwnd,int msg,IntPtr key,IntPtr info);
    [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint process);
    [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hwnd,System.Text.StringBuilder text,int cap);
    public delegate bool EnumHandler(IntPtr hwnd, IntPtr lparam);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumHandler handler,IntPtr data);
    public static IntPtr Find(uint pid) {
        IntPtr target=IntPtr.Zero;
        EnumWindows((h,a)=>{uint p;GetWindowThreadProcessId(h,out p); if (p!=pid) return true;
          var name=new System.Text.StringBuilder(256); GetWindowText(h,name,256);
          if(name.ToString().StartsWith("v2rayN - V")){target=h;return false;}return true;},IntPtr.Zero);
        return target;
    }
}
'@
function Require-OriginalProfile {
    $config=Get-Content -LiteralPath (Join-Path $AppDirectory 'guiConfigs\guiNConfig.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if([string]$config.IndexId -ne $Expected){throw 'profile_changed'}
}
function Find-ControlById([string]$Name){
    $window.FindFirst($scope,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty,$Name)))
}
function Send-TargetedEnter($Control) {
    $Control.SetFocus()
    Start-Sleep -Milliseconds 150
    $focused=[System.Windows.Automation.AutomationElement]::FocusedElement
    if ($focused.Current.ProcessId -ne $proc.Id -or [ProfileWindow]::GetForegroundWindow() -ne $hwnd) {throw 'focus_unavailable'}
    $found=$false
    for ($i=0;$i -lt 10 -and $focused;$i++){
        if ($focused.Current.AutomationId -eq $Control.Current.AutomationId){$found=$true;break}
        $focused=[System.Windows.Automation.TreeWalker]::RawViewWalker.GetParent($focused)
    }
    if(!$found){throw 'focus_mismatch'}
    foreach($key in @(16,17,18,91,92)){if([ProfileWindow]::GetAsyncKeyState($key) -lt 0){throw 'keyboard_busy'}}
    if(![ProfileWindow]::PostMessage($hwnd,0x100,13,1835009)){throw 'key_unavailable'}
    [void][ProfileWindow]::PostMessage($hwnd,0x101,13,-1071906815)
}
function Check-UniqueRow {
    $cond=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::DataItem)
    $rows=$grid.FindAll([System.Windows.Automation.TreeScope]::Children,$cond)
    if($rows.Count -ne 1){return $false}
    $matchesTarget=$rows[0].FindAll($scope,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.Name.Trim() -eq $label -or $_.Current.Name.Trim() -eq ($flag + $label)}
    return (@($matchesTarget).Count -eq 1)
}
$procs=@(Get-Process -Name v2rayN -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq (Join-Path $AppDirectory 'v2rayN.exe')})
if($procs.Count -ne 1){throw 'app_unavailable'}
$proc=$procs[0]
$hwnd=[ProfileWindow]::Find($proc.Id)
if(!$hwnd.ToInt64()){throw 'window_unavailable'}
Require-OriginalProfile
$previous=[ProfileWindow]::GetForegroundWindow()
$minimized=[ProfileWindow]::IsIconic($hwnd)
$hidden=![ProfileWindow]::IsWindowVisible($hwnd)
$flag=[char]::ConvertFromUtf32(0x1F1EF)+[char]::ConvertFromUtf32(0x1F1F5)
$label="AWS$([char]0x65e5)$([char]0x672c)$Target$([char]0x53f7)"
$restoreFilter=$false
try {
    if($minimized -or $hidden){[void][ProfileWindow]::ShowWindowAsync($hwnd,9);Start-Sleep -Milliseconds 600}
    [void][ProfileWindow]::SetForegroundWindow($hwnd)
    $window=[System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
    $scope=[System.Windows.Automation.TreeScope]::Descendants
    $grid=Find-ControlById 'lstProfiles'
    $edit=Find-ControlById 'txtServerFilter'
    if(!$grid -or !$edit -or !$window.Current.IsEnabled){throw 'list_unavailable'}
    $value=$edit.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    if($value.Current.Value){throw 'filter_busy'}
    $value.SetValue($label)
    $restoreFilter=$true
    Start-Sleep -Milliseconds 400
    Send-TargetedEnter $edit
    for($i=0;$i -lt 14;$i++){Start-Sleep -Milliseconds 150;if(Check-UniqueRow){break}}
    if(!(Check-UniqueRow)){throw 'target_not_unique'}
    Require-OriginalProfile
    if($Apply){
        if(!(Check-UniqueRow)){throw 'selection_changed'}
        Send-TargetedEnter $grid
        Start-Sleep -Milliseconds 900
        Write-Output 'requested'
    }else{
        $grid.SetFocus()
        Start-Sleep -Milliseconds 180
        if([System.Windows.Automation.AutomationElement]::FocusedElement.Current.ProcessId -ne $proc.Id){throw 'focus_mismatch'}
        Write-Output 'validated'
    }
} finally {
    if($restoreFilter -and $value.Current.Value -eq $label){$value.SetValue('');Start-Sleep -Milliseconds 420}
    if($hidden){[void][ProfileWindow]::ShowWindowAsync($hwnd,0)}
    elseif($minimized){[void][ProfileWindow]::ShowWindowAsync($hwnd,6)}
    if($previous -ne $hwnd -and $previous.ToInt64()){[void][ProfileWindow]::SetForegroundWindow($previous)}
}
