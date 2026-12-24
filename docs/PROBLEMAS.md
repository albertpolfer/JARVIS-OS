# Problemas y soluciones

Empieza siempre por `scripts\health-check.ps1`: dice qué falla y con qué se arregla.

| Pasa esto | Haz esto |
|---|---|
| PowerShell no deja ejecutar scripts | `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1` |
| El servicio no arranca | Mira `data\jarvis.log`. Si otro programa usa el puerto 8787, arranca con `$env:JARVIS_PORT=8790` |
| La ventana pide un código | Ejecuta `scripts\pair.ps1` y escríbelo. Dura 10 minutos |
| «Demasiados intentos» | Espera cinco minutos |
| «Falta iniciar sesión en Claude Code» | Ejecuta el comando de inicio de sesión que muestra `health-check.ps1` |
| «Has llegado al límite de uso» | Espera a que se renueve tu plan. Lo local sigue funcionando. Elegir Haiku en Ajustes gasta menos |
| «Claude Code usa una clave de API» | JARVIS no la usa para no generar cobros. Cierra esa sesión y entra con tu cuenta de claude.ai |
| «Ruta fuera de las carpetas autorizadas» | Añádela en Ajustes > Carpetas autorizadas |
| No te oye | Acepta el permiso de micrófono de la ventana y revisa Configuración de Windows > Privacidad > Micrófono |
| Se interrumpe solo | El altavoz entra por el micrófono: usa auriculares o baja el volumen |
| «Jarvis» no salta | Mira que el micrófono no esté tachado. Elige el micrófono y sube la sensibilidad en Ajustes > Voz |
| Git falla con «fork bomb» | `scripts\install-git.ps1` pone uno propio en `.tools`, sin tocar el de Windows |
| Responde lento | Cierra programas si la RAM supera el 90 %. Elige Sonnet en Ajustes > Voz |
| El iPhone no conecta | Comprueba que Tailscale está activo en los dos, que el PC no está suspendido y repite `remote-access.ps1` |
| El iPhone no deja usar el micrófono | Entra por `https://`, y revisa Ajustes de iOS > Apps > Safari > Micrófono |
| No llegan avisos al iPhone | Abre JARVIS desde el icono de la pantalla de inicio y actívalos en Ajustes |
| La app de Windows no compila | Borra `.tools\rustup`, `.tools\cargo` y `.tools\mingw64`, y ejecuta `build-desktop.ps1`. Mientras, usa `start.ps1` con el navegador |
| Base de datos dañada | `stop.ps1` y `restore.ps1 -File data\backups\la-última.zip` |
