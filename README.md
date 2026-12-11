# KINHAN Pad Manager

Programa para Windows que acompaña al disco HyperSpin + Rocket Launcher.
Detecta los mandos y escribe su mapeo en cada emulador.

Estado: **fases 0 a 6 hechas (2026-12-11).** Adaptadores: RetroArch, MAME
(y sus copias), Dolphin, DuckStation, PPSSPP, PCSX2, RPCS3, Supermodel,
Flycast, yuzu y Xenia. 142 pruebas automaticas.

## Recapitulacion: que hay hecho

| Fase | Que era | Estado |
| --- | --- | --- |
| 0 | Reconocimiento del disco en solo lectura | hecho. Informe en `emuladores.md` |
| 1 | Detector de mandos XInput + HID, escritura segura con copia | hecho |
| 2 | Primer adaptador: RetroArch | hecho |
| 3 | Mas adaptadores: MAME, PPSSPP, Dolphin, PCSX2 y el resto | hecho: 10 emuladores |
| 4 | Varios mandos a la vez, con orden y jugador 1..N | hecho |
| 5 | Ventana de la aplicacion | hecho |
| 6 | Actualizador de emuladores con vuelta atras | hecho: manifiesto, copia, comprobacion y vuelta atras |
| 7 | Instalador y guia de uso | pendiente. Hoy se usa `run.cmd` |

### Reglas del documento de diseno

| Regla | Como se cumple |
| --- | --- |
| Copia con fecha antes de escribir | `kinhan/safeio.py`, carpeta `_kinhan_backup\<fecha>\` |
| Escribir en temporal y renombrar | `atomic_write_text`. Despues lee lo escrito: si no coincide, repone la copia |
| No tocar Rocket Launcher | Ningun adaptador escribe ahi; solo se lee |
| No cambiar ruta ni nombre del ejecutable | Los ejecutables solo se leen |
| Avisar antes de cambiar | La ventana pide confirmacion y muestra las carpetas |
| Un adaptador por emulador, sin tocar los demas | `kinhan/emulators/` |
| Mando Xbox se mapea solo | XInput, sin prueba de botones |
| Mando generico: prueba de botones y tabla por modelo | "Aprender botones" y `data/pad_profiles.json` |
| Mando desconocido: copiar del mando 1 | Boton "Copiar del mando 1" |
| Dos mandos iguales se distinguen por su sitio | Indice o puerto segun el emulador |
| Mostrar emuladores y version | `py -3 -m kinhan emulators` |

### Como saber que funciona (checklist del documento)

| Prueba | Estado |
| --- | --- |
| Mando Xbox en MAME, sin tocar menus | no probado: falta un mando Xbox |
| Mando generico: aprender una vez y funciona despues | hecho con Wireless Gamepad y HORIPAD S |
| Dos mandos: se mueven los dos jugadores | hecho en Smash Bros (N64, RetroArch) |
| Actualizar PPSSPP y volver atras si falla | hecho con un paquete de prueba; falta con un emulador real |
| Rocket Launcher abre los juegos como antes | si: no se escribe en `RocketLauncher` |

Funciones de la ventana: lista de mandos, prueba de botones, "Aprender
botones" (21 pasos), "Copiar del mando 1", "Ver perfil", "Subir"/"Bajar" el
orden y "Mapear en todos los emuladores".

## Que emuladores configura hoy

| Emulador | Archivo | Estado |
| --- | --- | --- |
| RetroArch | `autoconfig\<driver>\<mando>.cfg` y `retroarch.cfg` | listo. Escribe el indice de cada jugador y su mapeo en `retroarch.cfg` |
| MAME y sus copias | `ctrlr\kinhan.cfg` y `ctrlr kinhan` en `mame.ini` | listo. Escribe en cada copia con `mame.ini`: `MAME`, `MAME - Fullscreen`, `Mame 0.184` |
| Dolphin | `User\Config\GCPadNew.ini` (secciones `[GCPad1..4]`) | listo. Usa el backend SDL (`Device = SDL/<numero>/<nombre>`), donde el numero cuenta los mandos que se llaman igual: asi dos mandos iguales no comparten jugador. Los nombres de boton y eje cambian entre Dolphin 5.0 y el nuevo; se eligen solos |
| DuckStation | `settings.ini` (secciones `[Pad1..4]`) | listo. Usa el indice real de SDL del mando |
| PPSSPP | `memstick\PSP\SYSTEM\controls.ini` | listo. Anade el mando sin borrar el teclado. `10-*` = mando generico, `20-*` = XInput. Incluye la palanca (`An.*`) |
| PCSX2 2.x | `inis\PCSX2.ini` | listo. SDL: `[Pad1]` y `[Pad2]` con `Cross = SDL-0/FaceSouth`. Cada jugador usa su mando SDL, sin importar que los dos se llamen igual. Las dos palancas y los gatillos. Conserva `Deadzone`, `AxisScale` e `InvertL`. |
| PCSX2 1.x | `inis\PAD.ini` | solo si la carpeta no tiene `PCSX2.ini`. LilyPad: `Binding N=uid, puerto, comando, ...`. El mando se reconoce por su `Instance ID` y, si falta, se crea el apartado. Esta version no separa dos mandos iguales por DirectInput: para eso hace falta PCSX2 2.x. |
| RPCS3 | `config\input_configs\global\Default.yml` (bloques `Player N Input`) | listo. Handler SDL y `Device = <nombre SDL> <numero>`; el numero cuenta los mandos que se llaman igual (1, 2...). Escribe los botones estandar y deja zonas muertas y LED |
| Supermodel | `Config\Supermodel.ini` (seccion `[ Global ]`) | listo. Cambia solo las claves `Input...`; deja el teclado y el resto del archivo |
| Flycast | `mappings\SDL_<mando>.cfg` | listo. Pregunta su nombre y sus botones a `SDL2.dll` |
| yuzu | `user\config\qt-config.ini` (secciones `player_N`) | listo. Usa el GUID del mando y los botones de SDL |
| Xenia | `gamecontrollerdb.txt` | listo. Anade una linea por mando (hasta 2) y deja las demas |
| Project64 | plugin de entrada | pendiente: guarda el mapa cifrado en el registro de Windows. N64 va por RetroArch |
| Demul | `padDemul.ini` | pendiente: sus numeros no estan documentados |
| MESS | `ctrlr\*.cfg` | pendiente: tiene un archivo ini por sistema (mas de 200) |
| VisualBoyAdvance-M | `vbam.ini` | pendiente: sus numeros no estan documentados |
| Snes9x, Mesen, Kega Fusion | - | no estan instalados; esos sistemas van por RetroArch |

Las copias de MAME sin `mame.ini` propio (`MAME Official latest emulator`,
`MAME Original Emulator`, `MAME Original emulator 0.199`, `HBMAME`) no se
tocan todavia: MAME solo carga el controlador si el archivo lo pide.

## Regla de mapeo (importante)

El programa asigna **todos los botones que la consola tenia de serie**, no
solo algunos. Una consola no tiene los mismos botones que otra, y eso esta
bien. Se reparte **por posicion**, como un DualShock: A derecha, B abajo,
X arriba, Y izquierda.

Al anadir o cambiar un adaptador, primero cuenta los botones de la consola
original y comprueba que cada uno tiene su linea en el archivo del emulador.
Si falta uno, el adaptador esta incompleto.

| Consola | Botones de serie | Estado |
| --- | --- | --- |
| NES, SNES, Mega Drive | A, B, X, Y, L, R, Start, Select, cruceta | RetroArch: completo |
| Nintendo 64 | A, B, C arriba/abajo/izquierda/derecha, L, R, Z, Start, cruceta, palanca | RetroArch: completo |
| GameCube | A, B, X, Y, Start, Z, L, R, cruceta, palanca y C-stick | Dolphin: completo |
| PlayStation 1 | cruz, circulo, cuadrado, triangulo, L1, L2, R1, R2, L3, R3, Start, Select, cruceta y dos palancas | DuckStation: completo |
| PlayStation 2 | igual que PlayStation 1 | PCSX2: completo (dos palancas) |
| PSP | cruz, circulo, cuadrado, triangulo, L, R, Start, Select, cruceta y palanca | PPSSPP: completo (con palanca) |
| Dreamcast | A, B, X, Y, Start, gatillos L/R, cruceta y palanca | Flycast: completo |
| Model 3 | 4 botones, Start, vista, volante, pedales y cambio | Supermodel: completo |
| Arcade | 6 botones, Start, moneda y joystick | MAME: completo |
| Nintendo Switch | A, B, X, Y, L, R, ZL, ZR, L3, R3, +, -, Home, cruceta y dos palancas | yuzu: completo |
| Xbox 360 | A, B, X, Y, LB, RB, gatillos, L3, R3, Start, Back, Guide, cruceta y dos palancas | Xenia: completo |

## Como se elige el mando de cada jugador

El orden de la lista es el numero de jugador: el primero es el jugador 1.
Ese orden se aplica de tres formas, segun el emulador:

1. **Por indice del sistema** (RetroArch, MAME, Supermodel): el programa
   pregunta el indice real a DirectInput (`kinhan/pads/dinput.py`) o a SDL
   (`kinhan/sdl.py`). No supone que sea el sitio en la lista.
2. **Por puerto o seccion** (PCSX2, Dolphin, DuckStation, PPSSPP, MAME):
   el jugador 1 va a la seccion o al puerto 1.
3. **Por nombre o GUID** (Flycast, yuzu, Xenia): el mapeo va al archivo del
   mando, no a un sitio.

## Que hace hoy

- Detecta mandos Xbox con XInput (4 puertos) y mandos genericos por HID.
- Avisa cuando un mando entra o sale (revisa cada segundo).
- Muestra los botones y ejes que se pulsan (prueba de mando).
- "Aprender botones" pide todas las funciones del mando: cruceta, A/B/X/Y,
  L1/R1, L2/R2, L3/R3, Select, Start, Home y las dos palancas. Guarda el
  resultado por modelo en `data/pad_profiles.json`.
- Si un mando HID no tiene mapeo aprendido, usa el reparto estandar por
  posicion y lo avisa. Un perfil aprendido con otro mando no se usa si pide
  botones o ejes que este mando no tiene.
- Escribe todos los mandos conectados, en el orden que tu eliges. RetroArch
  y yuzu aceptan hasta 8; Dolphin, DuckStation, PPSSPP y MAME, hasta 4;
  PCSX2, Supermodel y Xenia, 2. Si hay mas mandos que sitio, lo avisa.
- En RetroArch escribe, con copia, el indice de cada jugador y su mapeo en
  `retroarch.cfg`. Hace falta porque RetroArch usa esas claves antes que el
  perfil del mando: si el archivo tenia un mapeo viejo, el perfil no se usaba.
- En PCSX2 2.x el jugador 1 toma el primer mando de la lista y el jugador 2 el
  segundo. Se escribe el mismo mapeo que el boton *Automatic Mapping* de
  PCSX2: `Cross = SDL-0/FaceSouth`, `LUp = SDL-0/-LeftY`, y lo mismo con
  `SDL-1` para el jugador 2. Los mandos se distinguen por su numero de SDL, no
  por su nombre, asi que dos mandos iguales van cada uno a su jugador.
- En PCSX2 1.x el mando toma el puerto de su sitio en la lista y se reconoce
  por el `Instance ID` de DirectInput. Solo cambia el mapeo DualShock 2. Los
  mandos que no son jugador 1 ni 2 pierden su mapeo para no mover el puerto a
  la vez. Nunca escribe si PCSX2 esta abierto.
- Escribe el perfil de cada mando en RetroArch:
  `autoconfig\<driver>\<mando>.cfg`, con copia de respaldo con fecha.
- Un error en un emulador no para los demas: lo anota y sigue.

## Limites conocidos

- **RetroArch y los dos tipos de mando**: el driver `dinput` no ve los mandos
  Xbox y el driver `xinput` no ve los genericos. Con los dos tipos conectados
  a la vez, RetroArch solo puede con uno. La ventana lo avisa y ofrece cambiar
  el driver.
- **Dolphin**: la version nueva (con `Qt6Core.dll`) separa dos mandos iguales
  con `Device = SDL/<numero>/<nombre>`. Ese numero no es el indice del mando:
  cuenta los mandos que se llaman igual, en el orden en que los ve Dolphin.
  Para que coincida, el programa pregunta a SDL3 (`kinhan/sdl3.py`), la misma
  libreria que usa Dolphin. SDL3 va en `tools/sdl3/SDL3.dll`, que no se sube al
  repositorio: sin esa DLL se usan los numeros de SDL2 y la ventana avisa de
  que pueden no coincidir. Los botones se escriben por nombre (`Button E`,
  `Start`, `Shoulder L`, `Pad N`), no por numero. La 5.0 no puede: su SDL es vieja y no
  ve los mandos de Switch, y DirectInput los nombra igual. En la 5.0 se escribe
  el nombre de DirectInput y la ventana avisa de que los dos jugadores usan el
  mismo mando.
- **Mandos que dejan de responder**: al abrir la aplicacion se cierran y se
  vuelven a abrir los mandos, sin tocar Windows. Si sigue sin ir, el boton
  **Reiniciar mandos** apaga y enciende los dispositivos HID del mando; pide
  permiso a Windows (UAC). No toca los servicios de Bluetooth.
- **yuzu**: dos mandos iguales tienen el mismo GUID y no se pueden separar.
- **PCSX2 1.x y dos mandos iguales**: el plugin LilyPad de la 1.x no separa
  dos mandos que se llaman igual por DirectInput; el jugador 2 se queda sin
  mando aunque el archivo este bien. Por eso esta instalado PCSX2 2.x, que usa
  SDL, igual que RPCS3. La aplicacion elige el formato segun la carpeta: si
  existe `inis\PCSX2.ini` escribe el formato nuevo; si no, el viejo.
- **RPCS3** numera los mandos por su nombre de SDL: dos mandos iguales son
  `<nombre> 1` y `<nombre> 2`. El numero sale del orden de jugadores, no del
  indice de Windows, porque SDL no siempre ve los dos mandos a la vez. Si SDL
  no ve el mando en ese momento se usa el nombre que SDL da al modelo (por
  ejemplo `Wireless Gamepad` de DirectInput pasa a `Nintendo Switch Pro
  Controller`). Un mando que no este en esa lista se escribe con su nombre de
  DirectInput y la ventana lo avisa.
- **Project64, Demul, MESS, VisualBoyAdvance-M**: pendientes por lo explicado
  en la tabla. Los sistemas que van por ellos no reciben mapeo.

## Requisitos

- Windows 10 u 11.
- Python 3.9 o superior (en este PC: 3.11 y 3.13).
- Sin librerias externas: usa `ctypes` (XInput, `hid.dll`, `dinput8.dll`,
  `SDL2.dll`) y `tkinter`.

## Uso

```
py -3 -m kinhan gui               # ventana
py -3 -m kinhan discover          # fase 0: informe del disco (solo lectura)
py -3 -m kinhan pads              # ver mandos y botones en la consola
py -3 -m kinhan emulators         # emuladores, version y archivos
py -3 -m kinhan map               # escribir el mapeo en los emuladores
py -3 -m kinhan map --dry-run     # ver lo que se escribiria, sin escribir
```

Tambien `run.cmd` abre la ventana.

Para ver el orden de DirectInput, que es el que usan RetroArch y MAME:

```
py -3 tools/dinput_order.py
```

## Fase 6: actualizar un emulador

El programa no adivina versiones ni direcciones. Lee un **manifiesto**:

```
data/updates.json
{
  "PPSSPP": {
    "version": "1.18.0",
    "url": "https://.../PPSSPP_win.zip",
    "sha256": "huella sha256 del zip",
    "note": "opcional"
  }
}
```

Pasos que hace siempre, en este orden:

1. Descarga el zip (solo `https`) a una carpeta temporal.
2. Comprueba la huella SHA-256. Sin huella no instala una descarga.
3. Mira que el paquete traiga el ejecutable, con el mismo nombre.
4. Copia la carpeta del emulador a `_kinhan_backup\<fecha>\`.
5. Copia el paquete encima, sin borrar la configuracion del emulador.
6. Si el ejecutable no queda en su sitio, repone la copia y borra lo nuevo.

### Rocket Launcher despues de actualizar

El programa **no escribe nunca** en `RocketLauncher`: lo lee. Antes de
actualizar mira que sistemas abren ese emulador y que modulo usan
(`Settings\<Sistema>\Emulators.ini` y `Modules\<Modulo>\<Modulo>.ahk`):

- Si el modulo no existe, no actualiza. Con `--force` se puede saltar.
- Si el modulo se probo con otra version (`MEmuV`), lo avisa.
- Si el modulo pide una version minima ("0.212 onwards"), la compara.

Despues de actualizar:

- Comprueba que los archivos de mando siguen en su ruta.
- Vuelve a escribir el mapeo de los mandos conectados (`--no-map-pads` lo
  evita), porque la version nueva suele empezar sin mapeo.
- Recuerda probar un juego de cada sistema. Si falla, repone la copia.

Si un modulo de Rocket Launcher necesita cambios para la version nueva, eso
se hace a mano: el documento de diseno prohibe tocar `RocketLauncher`.

Comandos:

```
py -3 -m kinhan update --list
py -3 -m kinhan update --emulator PPSSPP --dry-run
py -3 -m kinhan update --emulator PPSSPP
py -3 -m kinhan update --emulator PPSSPP --rollback "ruta\a\PPSSPP.zip"
py -3 -m kinhan update --emulator PPSSPP --file "C:\descargas\PPSSPP.zip"
```

En la ventana: boton **Emuladores**. Muestra la version instalada, la del
manifiesto y los sistemas de Rocket Launcher. Tiene dos botones:

- **Actualizar el seleccionado**: pide confirmacion, hace la copia y cambia.
- **Volver atras (restaurar copia)**: lista las copias con fecha de ese
  emulador. Al elegir una, la repone y borra los archivos que no estaban en
  ella. Tambien se puede volver atras sin ventana:
  `py -3 -m kinhan update --emulator PPSSPP --rollback "ruta\a\PPSSPP.zip"`.

El manifiesto ya trae PPSSPP 2.0 (version oficial x64) para probar.

La prueba del documento pide abrir un juego despues de actualizar. Eso se
hace a mano: el programa no abre emuladores ni juegos.

## Como deshacer un cambio

Cada archivo que el programa toca deja una copia con fecha en
`_kinhan_backup\<fecha>\` junto al original. Copia la copia encima del archivo
y vuelve a estar como antes.

Para MAME: la copia de `mame.ini` tambien esta ahi. Si quieres quitar el
controlador, deja la linea `ctrlr` vacia otra vez.

## Seguridad

- Antes de escribir, copia el archivo a `_kinhan_backup\<fecha>\`.
- Escribe en un temporal y lo renombra. El archivo nunca queda a medias.
- No escribe nunca en `RocketLauncher` ni en `Modules`.
- No cambia nombres ni rutas de los ejecutables.
- Solo lee la lista de mandos del sistema; no abre emuladores.

## Estructura

```
kinhan/
  pads/        detector XInput + HID, modelo, orden de DirectInput
  emulators/   un adaptador por emulador
  safeio.py    respaldo y escritura atomica
  discovery.py fase 0, solo lectura
  profiles.py  mapeos aprendidos por modelo de mando
  padorder.py  orden de los mandos (jugador 1..N)
  ui/          ventana tkinter
tests/         pruebas de escritura segura, adaptadores y varios mandos
tools/         utilidades de comprobacion
emuladores.md  reconocimiento del disco y estado de cada adaptador
```

El programa crea dos archivos con tu configuracion cuando los necesita:
`data/pad_order.json` (orden de los mandos) y `data/pad_profiles.json`
(mapeos aprendidos). No vienen en el repositorio; si faltan, se empieza de
cero. El manifiesto de ejemplo esta en `data/updates.example.json`.

## Proximo

- Fase 7: instalador y guia de uso.
- Opcional: adaptadores de Project64, Demul, MESS y VisualBoyAdvance-M
  cuando haya una prueba en un juego que confirme su formato.

## Como probar con un mando

1. Conecta un mando Xbox o uno generico USB.
2. Abre `run.cmd` (o `py -3 -m kinhan pads` en la consola).
3. Pulsa "Buscar disco" y elige la carpeta del disco (por ejemplo `D:\Arcade`).
4. Pulsa botones: la ventana muestra el numero de cada boton.
5. En un mando generico, pulsa "Aprender botones" y sigue las instrucciones.
6. Si hay dos mandos, elige cual es el jugador 1 con "Subir" y "Bajar".
7. Pulsa "Ver perfil" para leer lo que se va a escribir.
8. Pulsa "Mapear en todos los emuladores". Pide confirmacion y hace copia.
9. Abre un juego y comprueba los botones y las dos palancas.

## Pruebas

```
py -3 -m unittest discover -s tests -v
```

## Licencia

MIT. Puedes usar, copiar, cambiar y repartir el programa, tambien para uso
comercial, siempre que dejes el aviso de copyright y este permiso. Viene sin
garantia de ningun tipo. Texto completo en `LICENSE`.
