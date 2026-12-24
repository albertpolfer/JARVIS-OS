"""Entiende una orden de PowerShell sin ejecutarla, con el analizador del propio PowerShell.

Un proceso auxiliar recibe el texto, lo analiza (Parser.ParseInput, que no ejecuta nada) y devuelve sus piezas.
"""
import json
import shutil
import subprocess
import threading

from . import proc

SCRIPT = r"""
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); [Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
while($null -ne ($l=[Console]::In.ReadLine())){
 try{
  $src=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($l)); $t=$null; $e=$null
  $a=[Management.Automation.Language.Parser]::ParseInput($src,[ref]$t,[ref]$e)
  $o=@{errors=@($e).Count;cmds=@();calls=@();sets=@();files=@();types=@();funcs=@();odd=0}
  foreach($n in $a.FindAll({$true},$true)){
   if($n.Background){$o.odd++}
   switch($n.GetType().Name){
    'CommandAst'{$o.cmds+=@{name=$n.GetCommandName();op="$($n.InvocationOperator)";text=$n.Extent.Text;args=@($n.CommandElements|Select-Object -Skip 1|%{@{k=$_.GetType().Name;t=$_.Extent.Text}})}}
    'InvokeMemberExpressionAst'{$o.calls+=@{static=$n.Static;on=$n.Expression.Extent.Text;name=$(if($n.Member -is [Management.Automation.Language.StringConstantExpressionAst]){$n.Member.Value}else{$null});args=@($n.Arguments|%{if($_){$_.GetType().Name}})}}
    'AssignmentStatementAst'{$o.sets+=$n.Left.Extent.Text}
    'FileRedirectionAst'{$o.files+=$n.Location.Extent.Text}
    'TypeExpressionAst'{$o.types+=$n.TypeName.FullName}
    'TypeConstraintAst'{$o.types+=$n.TypeName.FullName}
    'FunctionDefinitionAst'{$o.funcs+=$n.Name}
    {$_ -in 'UsingStatementAst','TypeDefinitionAst','ConfigurationDefinitionAst','DynamicKeywordStatementAst','InvokeMemberExpressionAstBase'}{$o.odd++}
   }}
  [Console]::Out.WriteLine(($o|ConvertTo-Json -Compress -Depth 6))
 }catch{[Console]::Out.WriteLine('{"errors":1}')}
}
"""
_lock = threading.Lock()
_p = None


def parse(cmd, seconds=8):
    """Las piezas de la orden, o None si no se ha podido analizar."""
    global _p
    with _lock:
        for _ in range(2):
            try:
                if not _p or _p.poll() is not None:
                    _p = subprocess.Popen([shutil.which("pwsh") or "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, creationflags=proc.NO_WINDOW)
                import base64
                _p.stdin.write(base64.b64encode(cmd.encode()) + b"\n")
                _p.stdin.flush()
                box = []
                t = threading.Thread(target=lambda out=_p.stdout: box.append(out.readline()), daemon=True)  # noqa: B023
                t.start()
                t.join(seconds)
                if box and box[0]:
                    d = json.loads(box[0])
                    return None if d.get("errors") or d.get("odd") else d
            except (OSError, ValueError):
                pass
            stop()
    return None


def stop():
    global _p
    if _p:
        proc.kill_tree(_p.pid)
        _p = None
