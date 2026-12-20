# Alarma de Recordatorios

Utilidad de escritorio minimalista y persistente para Windows 11 desarrollada en Python con CustomTkinter y llamadas directas a la API Win32 (`ctypes`). Opera como una ventana flotante compacta, semitransparente y siempre visible (`topmost`), diseñada para gestionar recordatorios con bajo impacto visual, icono en la bandeja del sistema y soporte nativo de *click-through* (transparencia a eventos del ratón).

---

## Arquitectura del sistema

El programa utiliza dos ventanas sin bordes (`overrideredirect`) acopladas en coordenadas de pantalla:

1. **Barra superior (`ReminderApp`)**: mantiene 32 px de altura fija, el indicador visual `CLIC`, los controles principales (`+`, `−`, `≡`, `×`) y el arrastre de posición.
2. **Cuerpo de alarmas (`body`)**: contiene las tarjetas de alerta activa, la lista desplazable de recordatorios y la barra de estado inferior.

El control de interactividad (*click-through* mediante `WS_EX_TRANSPARENT`) se alterna exclusivamente mediante el atajo global de teclado (`RegisterHotKey`) o desde el icono en la bandeja del sistema (*system tray*), manteniendo el switch `CLIC` de la barra superior como indicador visual de estado ON/OFF.

### Hilos de ejecución

| Hilo | Responsabilidad |
| :--- | :--- |
| Principal (Tkinter) | Renderizado de interfaz, verificación de vencimientos cada 500 ms y escritura de datos. |
| `_hotkey_worker` | Escucha mensajes `WM_HOTKEY` para alternar el modo fantasma total desde cualquier aplicación. |
| `_sound_worker` | Reproduce tonos `winsound.Beep` o archivos `.wav` de forma asíncrona sin bloquear la interfaz. |
| `tray_icon` (`pystray`) | Mantiene el icono y el menú contextual en el área de notificación (flecha desplegable) de Windows 11. |

### Instancia única

Al iniciar, el proceso crea un Mutex local (`Local\AlarmaRecordatorios_SingleInstance_v1`) mediante `kernel32.CreateMutexW`. Si ya existe una instancia en ejecución, el nuevo proceso finaliza silenciosamente para evitar colisiones sobre el archivo JSON y el atajo global.

---

## Requisitos

* **Sistema operativo**: Windows 10 / Windows 11 (algunas funciones dependen de Win32: *click-through*, *hotkey* global, audio `winsound` y registro de inicio automático).
* **Python**: 3.10 o superior (si se ejecuta desde código fuente).
* **Dependencias externas**: `customtkinter`, `pystray`, `pillow`.

---

## Instalación y ejecución

### Desde código fuente

1. Abrir PowerShell en la carpeta del proyecto e instalar las dependencias:

```powershell
python -m pip install --upgrade customtkinter pystray pillow
```

2. Ejecutar sin consola de fondo:

```powershell
pythonw main.py
```

Para depuración con salida de errores en terminal:

```powershell
python main.py
```

### Empaquetado a ejecutable (`.exe`)

1. Instalar PyInstaller:

```powershell
python -m pip install --upgrade pyinstaller
```

2. Compilar un ejecutable único sin ventana de consola:

```powershell
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name AlarmaRecordatorios --collect-all customtkinter --collect-all pystray main.py
```

* `--collect-all customtkinter` y `--collect-all pystray` incluyen los temas, recursos JSON y adaptadores de bandeja requeridos en tiempo de ejecución.
* Si se requiere un arranque más rápido o reducir falsos positivos de antivirus, sustituir `--onefile` por `--onedir` y conservar la carpeta completa generada en `dist\AlarmaRecordatorios\`.
* Opcional: añadir `--icon=icono.ico` para incrustar un icono personalizado en el ejecutable.

3. Mover `dist\AlarmaRecordatorios.exe` a una ubicación definitiva (por ejemplo, `C:\Apps\AlarmaRecordatorios\`). Si ya existen alarmas guardadas desde `main.py`, copiar también `alarmas_data.json` junto al ejecutable.

---

## Controles e interfaz

### Barra superior

| Control | Función |
| :--- | :--- |
| Arrastre con clic izquierdo | Mueve la ventana y guarda las coordenadas `x`, `y` en `alarmas_data.json`. |
| Switch `CLIC` (solo visual) | Indicador de estado no interactuable. **ON**: ventana interactuable (`CLIC ACTIVO`). **OFF**: ventana transparente al ratón (`GHOST TOTAL` / `BLOQ CLIC`) y opacidad reducida. Se conmuta mediante el atajo global o el icono de bandeja. |
| `+` | Abre el formulario `NUEVA ALARMA`. |
| `−` / `▼` | Colapsa o expande el cuerpo de alarmas. Se expande automáticamente al dispararse una alerta. |
| `≡` | Abre el panel `CONFIGURACION`. |
| `×` | Guarda la posición, detiene el audio, retira el icono de la bandeja y cierra la aplicación. |

### Icono en la bandeja del sistema (flecha desplegable de Windows 11)

El proceso permanece accesible desde el área de notificación mediante un icono circular azul generado en memoria. Su menú contextual permite:

* **Bloq/Desbloq clic (Ctrl+Alt+L)** *(acción por defecto)*: alterna el modo fantasma total.
* **Mostrar / Colapsar**: expande o repliega el cuerpo de alarmas.
* **Salir**: ejecuta el cierre limpio de la aplicación.

### Atajo global (Modo fantasma total)

* **`Ctrl + Alt + L`** (alternativa automática **`Ctrl + Alt + F8`** si la primera combinación está ocupada por otro programa).
* Activa `WS_EX_TRANSPARENT` tanto en la barra como en el cuerpo (`GHOST TOTAL`) y cambia el indicador visual `CLIC` a **OFF**. Pulsar la combinación nuevamente restaura la interactividad y vuelve el indicador a **ON**.
* Si una alarma vence mientras el modo fantasma está activo, el sistema desbloquea ambos componentes automáticamente, eleva la opacidad al 96% y hace parpadear el borde hasta que el usuario responda.

### Creación y edición de alarmas

* **Modos de tiempo**:
  * `HORA`: fecha (`YYYY-MM-DD`) y hora exacta (`HH:MM`).
  * `TIMER`: cuenta regresiva en minutos con accesos rápidos (`5M`, `15M`, `30M`, `60M`).
* **Repetición**:
  * `UNICA`: pasa a estado `COMPLETADA` al confirmarse.
  * `DIARIA`: reprograma al día siguiente conservando la hora base (`base_hhmm`).
  * `LUN-VIE`: omite sábados y domingos.
  * `INTERVALO`: reprograma sumando `intervalo_min` minutos desde el momento de confirmación.
* **Edición**: pulsar el botón `✎` o hacer doble clic en cualquier fila (activa o del historial). En modo `TIMER`, si el valor de minutos no se modifica, se preserva el tiempo restante exacto.
* **Acciones en alerta activa (`SONANDO`)**:
  * `OK`: confirma la tarea o la avanza al siguiente ciclo si es recurrente.
  * `+5M` / `+15M`: pospone la alerta sin alterar la hora base de las alarmas `DIARIA` o `LUN-VIE`.

---

## Configuración (`≡`)

| Parámetro | Descripción |
| :--- | :--- |
| `OPACIDAD ACTIVA` | Rango entero de `35%` a `100%`. Aplicado en modo interactivo. |
| `OPACIDAD BLOQ` | Rango entero de `20%` a `90%`. Aplicado en `BLOQ CLIC` y `GHOST TOTAL`. |
| `SONIDO` / `PROBAR` / `■` | Activa o silencia alertas, ejecuta una prueba inmediata o corta la reproducción en curso. |
| `AUDIO ALERTA` | Alterna entre `BEEP` (tonos de sistema) y `WAV` (archivo PCM externo validado con el módulo `wave`). Si el `.wav` no existe o no es PCM válido, el programa revierte al beep sin interrumpir la alerta. |
| `REPETICION ALERTA` | Intervalo entre repeticiones cuando `ALERTA INSISTENTE` está activo (`3S`, `5S`, `10S`, `30S`). Para archivos `.wav`, espera al menos la duración del audio + 0.15 s. |
| `INICIO WIN11` | Gestiona el arranque automático en el registro de usuario sin requerir privilegios de administrador. |
| `POSICION` | Ancla la ventana a una esquina (`SUP-IZQ`, `SUP-DER`, `INF-IZQ`, `INF-DER`). |
| `HISTORIAL` / `PURGAR` | Alterna la vista de alarmas completadas y permite eliminarlas de forma definitiva. |

---

## Inicio automático en Windows 11

El interruptor `INICIO WIN11` escribe y elimina la entrada `AlarmaRecordatorios` en:

```text
HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run
```

Además inspecciona `StartupApproved\Run` para reflejar el estado real si el usuario deshabilitó la entrada desde el Administrador de tareas.

| Estado | Significado |
| :--- | :--- |
| `REG: EXE` | Registrado apuntando al ejecutable actual. |
| `REG: PY` | Registrado apuntando al script mediante `pythonw.exe`. |
| `REG: OFF` | Sin entrada en el registro. |
| `BLOQ WIN` | La clave existe, pero Windows 11 la tiene deshabilitada en Aplicaciones de arranque. Reactivar el switch la habilita nuevamente. |
| `RUTA DIFF` | La ruta registrada difiere de la ubicación actual (por ejemplo, tras mover el `.exe`). Pulsar `SYNC` para actualizarla. |

Verificación manual por consola:

```powershell
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v AlarmaRecordatorios
```

---

## Persistencia de datos (`alarmas_data.json`)

El archivo se crea automáticamente en el mismo directorio de `main.py` o del `.exe` (independientemente del directorio de trabajo desde el cual Windows lance el proceso). Cada guardado se ejecuta de forma atómica escribiendo primero a `alarmas_data.json.tmp` y reemplazando el destino con `os.replace`.

### Estructura del JSON

```json
{
  "config": {
    "x": 1546,
    "y": 780,
    "alpha_active": 0.84,
    "alpha_locked": 0.5,
    "collapsed": false,
    "body_locked": false,
    "sound_enabled": true,
    "sound_mode": "BEEP",
    "wav_path": "",
    "repeat_alert_sec": 4,
    "position_preset": "INF-DER",
    "autostart": false
  },
  "alarmas": [
    {
      "id": "a1b2c3d4e5",
      "titulo": "REVISION DE SERVIDOR",
      "target_iso": "2026-12-20T18:30:00",
      "base_hhmm": "18:30",
      "modo": "HORA",
      "repetir": "DIARIA",
      "intervalo_min": 30,
      "insistente": true,
      "estado": "ACTIVA",
      "creada_iso": "2026-12-20T13:00:00"
    }
  ]
}
```

### Recuperación ante apagado o cierre

Si la fecha/hora objetivo (`target_iso`) de una alarma `ACTIVA` vence mientras el equipo está apagado o el programa cerrado, el recordatorio pasa automáticamente a `SONANDO` en el primer ciclo de verificación tras volver a iniciar.

---

## Solución de problemas

* **`JSON: ERR` en la barra de estado**: el archivo `alarmas_data.json` tiene sintaxis inválida o la carpeta no tiene permisos de escritura. Revisar el JSON o mover la aplicación a una carpeta con permisos de usuario.
* **`ERR: WAV NO PCM`**: `winsound.PlaySound` solo admite archivos `.wav` sin compresión (PCM). Convertir el audio a WAV PCM (16-bit, 44.1 kHz) y volver a cargarlo.
* **`SIN HOTKEY` en la barra de estado**: tanto `Ctrl + Alt + L` como `Ctrl + Alt + F8` están ocupados por otros procesos del sistema. El bloqueo y desbloqueo de clic continúa disponible desde el icono de la bandeja del sistema.
* **La ventana no responde a clics**: verificar si está activo `GHOST TOTAL` y desbloquear con `Ctrl + Alt + L` (o `Ctrl + Alt + F8`) o mediante el menú del icono en la bandeja del sistema.