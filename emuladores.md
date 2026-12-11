# Emuladores del disco KINHAN HyperSpin — Fase 0

Reconocimiento hecho el **2026-12-09** sobre el disco conectado.
Todo se leyó en modo solo lectura. No se escribió ni se cambió ningún archivo del disco.

- Disco: `D:` (etiqueta `HyperSpin Attraction`, 12 TB)
- Carpeta Arcade: `D:\Arcade`
- Menú: `D:\Arcade\HyperSpin Attraction.exe`
- Rocket Launcher: `D:\Arcade\RocketLauncher` (contiene `Settings`, `Modules`, `Plugins`)
- Emuladores: `D:\Arcade\Emulators` (457 entradas: carpetas de emulador y `.cfg` por sistema)

Regla de trabajo: **el programa nunca escribe en `RocketLauncher`**. Solo lee
`Settings\*.ini` y `Modules\*.ahk`.

---

## 1. Tabla resumen

| Emulador | Instalado | Ejecutable (ruta real) | Archivo de mandos | Formato |
| --- | --- | --- | --- | --- |
| RetroArch | Sí | `Emulators\RetroArch\retroarch.exe` | `autoconfig\<driver>\<mando>.cfg` | texto `clave = "valor"` |
| MAME 0.228 | Sí | `Emulators\MAME\mame64.exe` | `mame.ini` (`ctrlr`) + `ctrlr\*.cfg` + `cfg\default.cfg` | ini y XML |
| Dolphin | Sí | `Emulators\Nintendo GameCube & Wii\Dolphin.exe` | `User\Config\GCPadNew.ini` | ini con secciones `[GCPad1]` |
| PCSX2 | Sí | `Emulators\Sony PlayStation 2\pcsx2.exe` | `inis\PAD.ini` (LilyPad) | ini con secciones `[Pad 0 0]` |
| DuckStation | Sí | `Emulators\Duckstation\duckstation-qt-x64-ReleaseLTCG.exe` | `settings.ini` sección `[Pad1]` + `inputprofiles\*.ini` | ini, nombres SDL |
| PPSSPP | Sí | `Emulators\PPSSPP\PPSSPPWindows64.exe` | `memstick\PSP\SYSTEM\controls.ini` | ini, formato `1-19` |
| Project64 | Sí | `Emulators\Project64\Project64.exe` | `Config\Project64.cfg` (lo escribe el plugin de entrada) | ini, sin bloque de botones legible |
| Flycast | Sí | `Emulators\Flycast\flycast.exe` | `emu.cfg` sección `[input]` + `mappings\SDL_<mando>.cfg` | ini y bindings `0-:btn_...` |
| Supermodel | Sí | `Emulators\Sega Model 3\Supermodel.exe` | `Config\Supermodel.ini` | ini, valores `"JOY1_BUTTON8"` |
| Snes9x | **No** | — | — | SNES va por RetroArch (`snes9x` core) |
| Mesen | **No** (solo core) | — | — | NES va por RetroArch (`mesen` / `nestopia`) |
| Kega Fusion | **No** | — | — | Mega Drive va por RetroArch (`genesis_plus_gx`) |
| Redream | **No** | — | — | Dreamcast va por RetroArch (emulador por defecto) |

Otras copias de MAME en el disco: `MAME Official latest emulator` (0.227),
`MAME Original Emulator`, `MAME Original emulator 0.199`, `Mame 0.184`, `HBMAME` 0.228.

---

## 2. Detalle por emulador

### RetroArch — dificultad baja (primera entrega)

Varios mandos: RetroArch elige el mando por su sitio en la lista de
DirectInput (`input_playerN_joypad_index`) y da prioridad a las claves
`input_playerN_*_btn/axis` de `retroarch.cfg` sobre el perfil de
`autoconfig`. Si el archivo tiene un mapeo viejo, el perfil no se usa: el
mando 2 se quedaba con lo que ya habia. El adaptador escribe ahora el indice
real de cada mando (preguntado a `dinput8.dll`) y el mapeo de cada jugador en
`retroarch.cfg`, con copia. Si no encuentra el mando en DirectInput, lo avisa
y deja el indice que ya tenia.
- Driver de entrada: **`dinput`** (`retroarch.cfg`, línea 235).
- Driver de mandos: **`xinput`** (`input_joypad_driver`, línea 274).
  Este es el que manda: RetroArch lee los perfiles de `autoconfig\xinput\`.
  Con `xinput` solo funcionan mandos que Windows vea por XInput.
  Un mando genérico o un mando de Switch necesita `dinput`.
- Carpeta de perfiles en uso: `Emulators\RetroArch\autoconfig\xinput\`.
  Ya existen perfiles de ejemplo: `XBOX_360.cfg`, `Controller (Xbox One For Windows).cfg`.
- Aviso: `joypad_autoconfig_dir` vale `":\autoconfig"` (le falta la letra de la unidad).
  Esa ruta no es válida, así que se usa `autoconfig\<driver>` dentro de la carpeta del emulador.
  El programa **no** cambia `retroarch.cfg`.
- Formato de un perfil: texto plano con `clave = "valor"`.
  Claves de dispositivo: `input_driver`, `input_device`, `input_device_display_name`,
  `input_vendor_id` (decimal), `input_product_id` (decimal).
  Claves de mapeo: `input_<boton>_btn = "N"`, `input_<eje>_plus_axis = "+N"`,
  `input_l2_axis = "+4"`, D-pad `input_up_btn = "h0up"`.
- `config_save_on_exit = "false"`: RetroArch no reescribe la configuración al salir. Bien para nosotros.
- Prueba de arranque: `retroarch.exe --version`.

### MAME 0.228 — dificultad media
- `mame.ini`: `ctrlrpath ctrlr`, `joystick 1`, `ctrlr` vacío (sin controlador activo).
- Mando por juego en `cfg\<juego>.cfg`; mando global en `cfg\default.cfg`;
  mando fijo del operador en `ctrlr\<nombre>.cfg` (XML `mameconfig` con `<port>` y `<newseq>`).
- Regla de seguridad: si se usa `ctrlr`, hay que poner su nombre en `mame.ini`.
  Eso cambia la configuración de MAME, no la de Rocket Launcher.

### Dolphin — dificultad media
- Portátil: existe `portable.txt`. Configuración en `User\Config\`.
- `GCPadNew.ini` tiene una sección por jugador (`[GCPad1]`..`[GCPad4]`), con
  `Device = DInput/0/<nombre>` y valores como ``Buttons/A = `Button 1` ``,
  ``Main Stick/Up = `Axis Y-` ``, ``D-Pad/Up = `Hat 0 N` ``.
- Ojo: la configuración actual apunta a un mando Bluetooth concreto por nombre.

### PCSX2 — dificultad media

Regla: el adaptador escribe todos los botones del DualShock 2, incluidas las
dos palancas. Palanca izquierda ejes 0/1 (comandos 33/35 y 32/34); palanca
derecha ejes 2/3 (comandos 37/39 y 36/38).
- Portátil: existe `portable.ini`. Configuración en `inis\`.
- `inis\PAD.ini` es del plugin **LilyPad**: `[General Settings]` y una sección
  `[Pad 0 0]` por mando. `XInput=1` y `DirectInput Game Devices=1`.
- Hay también `inis\PCSX2_ui.ini`, `inis\PCSX2_vm.ini` y `inis\PAD.pad`.

### DuckStation — dificultad media
- Portátil: existe `portable.txt`. Configuración en `settings.ini`.
- Botones por posicion: A = circulo, B = cruz, X = triangulo, Y = cuadrado,
  igual que PCSX2 y PPSSPP.
- El valor `SDL-N` usa el indice de SDL del mando. El adaptador pregunta ese
  indice a `SDL2.dll`; antes suponia que era el sitio en la lista.
- Sección `[Pad1]` (y siguientes) con nombres SDL: `Up = SDL-0/DPadUp`,
  `Cross = SDL-0/A`, `L2 = SDL-0/+LeftTrigger`, `LLeft = SDL-0/-LeftX`.
- Carpeta `inputprofiles\` con perfiles de ejemplo (`Xbox Controller.ini`).

### PPSSPP — dificultad baja

Regla: el adaptador escribe todos los botones del PSP, incluida la palanca.
Claves `An.Up`, `An.Down`, `An.Left`, `An.Right` con codigos 4003, 4002, 4001
y 4000. El 4003 es arriba y el 4002 abajo: al reves, el eje sube cuando se
baja (fallo encontrado el 2026-12-10 y corregido).

El numero de dispositivo (`10-*`, `11-*`) es el indice de SDL del mando, no su
sitio en la lista. Se pregunta a `SDL2.dll`. Si no responde, se usa el sitio.

Botones por posicion, igual que PCSX2: A (derecha) = circulo, B (abajo) =
cruz, X (arriba) = triangulo, Y (izquierda) = cuadrado. El codigo de XInput se
elige por la accion del PSP (Cross 96, Circle 97, Square 99, Triangle 100), no
por el nombre del boton.
- `memstick\PSP\SYSTEM\controls.ini`, sección `[ControlMapping]`.
- Cada acción tiene lista de códigos `dispositivo-codigo`: `Up = 1-19,20-19,10-19`.
- `memstick\PSP\SYSTEM\ppsspp.ini` guarda el resto de la configuración.

### Project64 — dificultad media, con riesgo
- `Config\Project64.cfg` guarda ajustes generales, no el mapa de botones.
  El mapa lo guarda el plugin de entrada (`Project64 input plugin 3.0.1`).
- Pendiente: abrir el plugin y confirmar dónde escribe el mapa antes de escribir nada.

### Flycast — hecho
- `emu.cfg`, sección `[input]`: `device1 = 0` .. `device4 = 10`, `maple_sdl_joystick_N`,
  `RawInput = no`. El adaptador no toca este archivo.
- Mapas por mando SDL en `mappings\SDL_<nombre>.cfg`, con líneas
  `bind0 = 0-:btn_analog_left` y `bind10 = 13:btn_dpad1_left`.
- Flycast usa los números de **SDL**, no los de DirectInput. `kinhan\sdl.py`
  carga la `SDL2.dll` del disco y pide el nombre y el mapa del mando.
- Este mando sale como `Nintendo Switch Pro Controller` (VID 057E, PID 2009).
  Botones SDL: `a:b0`, `b:b1`, `x:b2`, `y:b3`, cruceta `b11`..`b14`,
  gatillos `a4`/`a5`.
- Reparto por posición: A abajo, B derecha, X izquierda, Y arriba;
  Z y C en los botones de arriba (L1/R1); Start y Select directos.

### yuzu — hecho
- `user\config\qt-config.ini`, sección `[Controls]`. Una clave por función y
  jugador: `player_0_button_a`, `player_0_lstick`, `player_1_button_a`...
- Cada valor es texto de SDL: `engine:sdl,port:0,guid:<GUID>,button:N`,
  `...,axis:N,threshold:0.500000,invert:+` o `...,hat:0,direction:up`.
- El archivo también tiene el valor por defecto: `player_0_button_a\default=false`.
  El programa cambia solo la línea del valor.
- El mando se busca por GUID. Dos mandos iguales tienen el mismo GUID y el
  emulador no los separa.

### Xenia (canary) — hecho
- `gamecontrollerdb.txt`: una línea por mando, formato SDL:
  `<guid>,<nombre>,a:b0,b:b1,...,platform:Windows,`.
- El programa borra la línea vieja del mismo mando y escribe la nueva.
- Xenia lee los mandos por SDL si `hid = "any"` en `xenia.config.toml`.
- Dos carpetas en el disco: `xenia` y `xenia-canary`. El adaptador usa
  `xenia-canary` si existe, porque Rocket Launcher abre `xenia_canary.exe`.

### Supermodel — dificultad media
- `Config\Supermodel.ini`: `InputStart1 = "KEY_1,JOY1_BUTTON8"`,
  `InputJoyUp = "JOY1_YAXIS_NEG,JOY1_POV1_UP"`.
- Cada juego tiene su bloque con las mismas claves `Input...`.
- `Config\Games.xml` define los juegos. Si tiene texto fuera de las etiquetas,
  el emulador falla con `Failed to parse Config/Games.xml` y no arranca nada.
- Coche (claves globales, un solo jugador): `InputAccelerator` = boton A,
  `InputBrake` = boton B, `InputHandBrake` = boton X, `InputViewChange` = boton Y,
  `InputGearShiftUp/Down` = gatillos R/L. `InputSteering` = eje X del stick
  izquierdo; `InputSteeringLeft/Right` = stick y cruceta.

---

## 3. Emuladores que Rocket Launcher usa de verdad (por defecto)

Según `RocketLauncher\Settings\<Sistema>\Emulators.ini`:

| Sistema | Emulador por defecto | Ruta que apunta Rocket Launcher |
| --- | --- | --- |
| Nintendo 64 | RetroArch | `..\emulators\RetroArch\retroarch.exe` |
| Nintendo Entertainment System | RetroArch | `..\emulators\RetroArch\retroarch.exe` |
| Sega Dreamcast | RetroArch | `..\emulators\RetroArch\retroarch.exe` |
| Sony PlayStation 2 | pcsx2 | `..\emulators\Sony PlayStation 2\pcsx2.exe` |
| Nintendo GameCube | Dolphin | `..\emulators\Nintendo GameCube & Wii\Dolphin.exe` |
| Sega Model 3 | Supermodel | `..\emulators\Sega Model 3\Supermodel.exe` |
| Sony PSP | PPSSPP | **(sin `Emu_Path` en el archivo)** |
| Arcade | Arcade | `..\emulators\Arcade\arcade64.exe` |

Todas las rutas son relativas a `RocketLauncher`, es decir, a `D:\Arcade\Emulators`.

`Global Emulators.ini` define 12 emuladores más (MAME, MESS, Demul, etc.).
MAME global: `..\emulators\MAME\mame64.exe`.

## 4. Fallos del disco que hay que confirmar antes de la fase 1

Estos puntos no cuadran con lo que dice el manual del disco. No se tocaron.

1. La carpeta `D:\Arcade\Emulators\Arcade` **no existe**, pero el sistema Arcade
   apunta a `..\emulators\Arcade\arcade64.exe`. ¿El sistema Arcade arranca en este disco?
2. El sistema Sony PSP usa `PPSSPP` pero no tiene `Emu_Path` en `Emulators.ini`
   ni en `Global Emulators.ini`.
3. `joypad_autoconfig_dir` de RetroArch no tiene letra de unidad (`":\autoconfig"`).
4. Dolphin tiene guardado un mando Bluetooth por nombre. Si no está, Dolphin no encuentra dispositivo.

## 5. Datos que faltan para cerrar la fase 0

- Un mando Xbox y un mando genérico conectados al PC, para la prueba real.
- Un juego corto de prueba por emulador. Candidatos a confirmar:
  - RetroArch: un ROM de SNES o NES desde `D:\Arcade\collections\`.
  - MAME: cualquier juego de `D:\Arcade\collections\Arcade\roms`.
- Confirmar la versión real de cada emulador (se lee al arrancar, fase 6).

## 6. Estado de los adaptadores (2026-12-09)

| Emulador | Adaptador | Archivo que escribe | Probado en el disco |
| --- | --- | --- | --- |
| RetroArch | sí | `autoconfig\dinput\<mando>.cfg` | sí, escritura y copia |
| MAME | sí | `ctrlr\kinhan.cfg` + `ctrlr kinhan` en `mame.ini` | sí, escritura y copia |
| Dolphin | sí (DInput) | `User\Config\GCPadNew.ini` | sí, escritura y copia |
| DuckStation | sí | `settings.ini` sección `[Pad1..4]` | sí, escritura y copia |
| PPSSPP | sí | `memstick\PSP\SYSTEM\controls.ini` | sí, escritura y copia |
| PCSX2 | sí | `inis\PAD.ini` secciones `[Device N]` | sí, pero falta un paso manual (ver abajo) |
| Project64 | no | plugin de entrada | el mapa no está en un archivo de texto: va cifrado en `HKCU\Software\Project64` |
| Flycast | sí | `mappings\SDL_<mando>.cfg` | sí, escritura y copia (nombre y botones desde SDL) |
| Supermodel | sí | `Config\Supermodel.ini` sección `[ Global ]` | sí, escritura y copia |
| yuzu | sí | `user\config\qt-config.ini` claves `player_N_*` | sí, escritura y copia (GUID y botones desde SDL) |
| Xenia (canary) | sí | `gamecontrollerdb.txt` | sí, escritura y copia (una línea por mando) |
| Demul | no | `padDemul.ini` | pendiente: números sin documentar |
| MESS | no | `ctrlr\*.cfg` | pendiente: un ini por sistema |
| VisualBoyAdvance-M | no | `vbam.ini` | pendiente: números sin documentar |

Todavía sin probar en un juego real: MAME, Dolphin, DuckStation, PPSSPP y PCSX2.

PCSX2 (LilyPad) necesita dos pasos:
1. Abrir PCSX2 una vez con el mando conectado. LilyPad añade el mando a `PAD.ini`.
2. Pulsar "Mapear en todos los emuladores".

El puerto de LilyPad es el jugador: el primer mando de la lista va al puerto 0.
Si el mando esta en el segundo sitio, funcionara como jugador 2. Usa "Subir"
para ponerlo primero.

Al escribir una seccion `[Device N]` solo se cambian las lineas DualShock 2
(padtype 1). Las de otros tipos de mando y las de force feedback no se tocan.
El D-pad se escribe como POV (`0x03100000`, `0x04100000`...).

Códigos de PPSSPP confirmados en el código fuente: `1-*` teclado,
`10..19` mandos genéricos, `20..23` XInput. Los botones del mando genérico
son `188 + índice del botón`.

### Estado al 2026-12-10 (repaso de estabilidad)

Comprobado en el disco con los dos mandos conectados (Wireless Gamepad
`057E:2009` y HORIPAD S `0F0D:00C1`): `py -3 -m kinhan map --root D:\Arcade
--dry-run` recorre los 12 adaptadores sin errores (10 emuladores y 3 copias
de MAME) y 85 pruebas automaticas pasan.

Fallos encontrados y corregidos en este repaso:

1. **RetroArch no aplicaba el perfil.** El `retroarch.cfg` del disco tenia un
   bloque `# --- auto-generated by controller-autoconfig ---` con claves
   `input_player1_*_btn`. RetroArch les da prioridad sobre el perfil de
   `autoconfig`, asi que el mando usaba un mapeo viejo tipo Xbox. Ahora el
   adaptador escribe el mapeo de cada jugador en `retroarch.cfg`, con copia.
2. **El orden de la lista no llegaba a RetroArch.** RetroArch elige el mando
   por su indice en DirectInput. El adaptador lo pregunta a `dinput8.dll` y
   escribe `input_playerN_joypad_index`. Comprobado: jugador 1 = indice 0
   (Wireless), jugador 2 = indice 1 (HORIPAD).
3. **DuckStation suponia el indice de SDL.** Ahora pregunta el indice real
   del mando a `SDL2.dll`.
4. **Mando HID sin perfil aprendido.** Se quedaba sin A/B/X/Y. Ahora recibe
   el reparto estandar por posicion. Un perfil aprendido con otro mando no
   se usa si pide botones o ejes que este mando no tiene.
5. **Mandos que sobraban.** Se perdian en silencio cuando el emulador tenia
   menos jugadores que mandos. Ahora se avisa, con el nombre del mando.
6. **Copias de MAME.** El disco tiene varias; solo se configuraba `MAME`.
   Ahora se escribe en cada copia con `mame.ini`: `MAME`, `MAME - Fullscreen`
   y `Mame 0.184`.
7. **Un emulador con error paraba el resto.** Ahora la ventana y la consola
   lo anotan y siguen con los demas.
8. **Escritura sin comprobar.** Ahora, despues de escribir, se lee el archivo:
   si no coincide con lo pedido, se repone la copia y se avisa. Es la regla
   del documento de diseno ("si algo falla, repone la copia").

Tambien se anadio `py -3 -m kinhan emulators`, que muestra cada emulador, la
version de su ejecutable y cuantos de sus archivos de mandos existen. No abre
nada: lee la version del archivo.

Fase 6 (actualizador): `kinhan/updater.py` y `py -3 -m kinhan update`. Lee un
manifiesto (`data/updates.json`) con version, direccion y huella SHA-256;
descarga por https, comprueba la huella, copia la carpeta entera a
`_kinhan_backup\<fecha>\`, instala sin borrar la configuracion y repone la
copia si el ejecutable no queda en su sitio. Solo se actualiza un emulador a
la vez y nunca se toca `RocketLauncher`.

`kinhan/rocketlauncher.py` lee (sin escribir) que sistemas abren cada
emulador, que modulo usan y con que version se probo (`MEmuV`). El
actualizador no sigue si falta un modulo, avisa si la version nueva cambia de
rama y, al terminar, vuelve a escribir el mapeo de los mandos. Comprobado en
el disco: RetroArch 110 sistemas, MAME 10, PCSX2 5, Dolphin 4, Flycast 4,
MAME 0.184 3, PPSSPP 2 y 1 cada uno de Supermodel, yuzu y Xenia, sin errores
de modulo.

Sigue pendiente, con motivo:

- Copias de MAME sin `mame.ini` propio (`MAME Official latest emulator`,
  `MAME Original Emulator`, `MAME Original emulator 0.199`, `HBMAME`).
- Project64, Demul, MESS y VisualBoyAdvance-M (formato cifrado, sin
  documentar o con un ini por sistema).
- RetroArch con los dos tipos de mando a la vez: el driver `dinput` no ve los
  mandos Xbox y el driver `xinput` no ve los genericos.
- Prueba en juego de MAME, Dolphin, DuckStation, PPSSPP, Supermodel, Flycast,
  yuzu y Xenia.

## 7. Cómo volver a generar este reconocimiento

```
py -3 -m kinhan discover --root D:\Arcade
```

Escribe `emuladores.encontrados.md` con rutas y archivos encontrados.
