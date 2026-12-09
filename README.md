# TELECOM-LAB — Transmisión de Texto por Sonido Ultrasónico (FSK + ARQ + Hamming)

La pantalla principal (`/`, también disponible en `/mobile`) es un **chat por sonido**.
El laboratorio (`/lab`) ofrece un recorrido de cinco temas para la exposición.

### Por dónde empezar a leer el código

1. [main.py](main.py) arranca el servidor local. En Vercel, el punto de entrada es
   [asgi.py](asgi.py). Ambos crean la aplicación de [app/server.py](app/server.py),
   que publica las páginas y aloja la simulación original de Python.
2. [mobile.html](app/static/mobile.html) define el chat. Al pulsar **Enviar**,
   [chat.js](app/static/chat.js) toma el texto y llama a
   [acoustic-link.js](app/static/acoustic-link.js). El enlace divide el texto UTF-8
   en bloques, espera confirmaciones y reintenta los bloques sin respuesta.
3. [acoustic.js](app/static/acoustic.js) convierte cada bloque en tonos FSK y
   vuelve a separar los tonos captados. Aplica Hamming para recuperar errores
   pequeños y compara el CRC antes de entregar una trama al enlace.
   [microphone-worklet.js](app/static/microphone-worklet.js) copia las muestras del
   micrófono al hilo de la página con la salida de audio silenciada.
4. [lab.html](app/static/lab.html) y [lab.js](app/static/lab.js) presentan los
   ejemplos. [lab-demo.js](app/static/lab-demo.js) usa el mismo módem y protocolo
   que el chat y pasa las muestras directamente entre dos receptores simulados.
5. [phy/](phy/) contiene la señal y las perturbaciones del simulador de Python.
   [link/](link/) contiene sus tramas, comprobaciones y reintentos.
   [audio/](audio/) reúne los adaptadores de captura y reproducción.
   [viz/](viz/) prepara los resultados para exportar. [android_app/](android_app/)
   contiene la vista Android anterior.

Los archivos JSON se explican aquí porque su formato no admite comentarios:

| Archivo | Qué configura |
| --- | --- |
| [vercel.json](vercel.json) | `$schema` permite validar el formato. `framework` indica FastAPI. `functions.asgi.py.maxDuration` fija un máximo de 60 segundos para esa función. |
| [Manifest web](app/static/manifest.json) | `name`, `short_name` y `description` describen la app. `start_url` abre el chat. `display` y `orientation` controlan la presentación instalada. `background_color` y `theme_color` dan los colores de la ventana. Cada entrada de `icons` indica la ruta, las dimensiones y el formato de la imagen. |
| [Manifest de la vista Android anterior](android_app/app/src/main/assets/www/manifest.json) | Define la identidad, entrada, modo de ventana, colores e iconos de la página que acompaña a la versión Android anterior. |

[`.python-version`](.python-version) indica la versión de Python pedida por el
proyecto. El código de las pruebas está en [tests/](tests/) y cubre tanto el
protocolo del chat como la API, el laboratorio y el simulador original.

Publicado en **https://astracomms.vercel.app** con Python 3.14 y el punto de
entrada `asgi:app`. Vercel instala las dependencias de `pyproject.toml`.
Para actualizar el despliegue desde esta carpeta vinculada:

```powershell
npx vercel@latest deploy --prod
```

En Vercel los registros se envían a consola y la caché de Matplotlib se guarda
en el directorio temporal. `.vercelignore` excluye certificados, registros,
entornos locales y archivos de desarrollo. El chat procesa el audio localmente
en cada navegador; no envía los mensajes al servidor.

Para probar el chat, recarga la web con HTTPS en **ambos** dispositivos, activa
la escucha y permite el micrófono en ambos. Escribe un mensaje corto y pulsa
**Enviar**. La bocina emite FSK; el receptor corrige errores, comprueba CRC-16
y devuelve una confirmación también por sonido. No se envía el texto por red.
Cada dispositivo puede enviar y recibir por turnos; la escucha continúa entre
mensajes mientras la app siga abierta, visible y con el audio activo.

La emisión predeterminada usa 18.5/19.5 kHz, 240 baudios y nivel digital del 10%.
El receptor busca ambas velocidades y las dos bandas altas que admite el equipo.
Si seleccionas la banda audible en Ajustes, selecciónala en ambos equipos.
El nivel digital no mide decibeles ni garantiza que la emisión sea inaudible.
Los mensajes admiten hasta 64 bytes UTF-8, sin recorte silencioso. El historial
permanece en memoria y se borra al recargar.

**Prueba entre equipos:** en Ajustes pulsa **Preparar receptor** en un equipo y
**Probar canal** en el otro. Mantén ambos visibles y cerca, sin cambiar el volumen
durante la prueba. Se prueban dos bandas cercanas al ultrasonido con niveles de
10% y 22%, y una velocidad menor cuando corresponde. Si seleccionaste la banda
audible, solo se prueba esa banda. Los canales que responden se prueban dos
veces más con el mismo receptor. Se requieren al menos dos respuestas y se
prefiere la combinación más consistente, considerando el peor resultado en
ambas direcciones. El canal ganador
se configura en ambos mediante un intercambio acústico. Si no hay respuesta,
la app informa el fallo y no inventa una recomendación. La preparación dura
150 segundos; la duración del barrido depende de cuántos canales respondan.
Prueba de nuevo si
cambias los dispositivos, la distancia, la orientación o el volumen del sistema.

El chat usa un protocolo acústico v3, independiente del simulador del laboratorio:

- Bloques de hasta 16 bytes con CRC-16, Hamming extendido (8,4) e intercalado de
  ocho palabras. Corrige un bit por palabra; el CRC descarta daño no recuperable.
- Filtro de banda, búsqueda del mejor alineamiento del preámbulo y ajuste de
  fase de símbolo durante la recepción. El decodificador puede reconsiderar
  decisiones de bits débiles y solo acepta resultados con CRC válido.
- Hasta tres intentos por bloque. Tras un fallo, el emisor baja a 120 baudios.
  Si falla de nuevo puede probar la otra banda alta sin subir el nivel. Los
  bloques siguientes usan el ajuste que funcionó.
- Reensamble UTF-8 antes de mostrar el mensaje y supresión de duplicados.
- Un receptor seleccionado confirma los bloques; los demás siguen recibiendo
  la difusión. «Recibido por un dispositivo» confirma al menos uno, no todos.
  Las respuestas iniciales usan ranuras aleatorias para reducir colisiones.
- «Sin confirmación» puede significar que el mensaje llegó pero se perdió la
  respuesta: revisa el receptor antes de volver a enviarlo manualmente.
- Fase continua, transiciones de frecuencia suaves y entrada/salida gradual;
  captura mediante AudioWorklet, con ScriptProcessor solo en navegadores antiguos.

Esta versión requiere actualizar ambos navegadores: el formato anterior de
dos tonos a 25/40 baudios no es compatible con el nuevo chat. `/lab` conserva
su protocolo y sus controles originales.

Es una difusión acústica cercana sin cifrado: cualquier receptor compatible en
alcance puede escucharla. La audibilidad y el alcance dependen de los equipos y
de las personas; aún se requiere una prueba entre dispositivos físicos.
El proyecto Android conserva su vista previa anterior hasta actualizar sus assets.

Pruebas del chat: `node --test tests/test_acoustic.cjs tests/test_acoustic_link.cjs tests/test_chat_ui.cjs`.
Incluyen PCM con ruido/eco, errores corregibles y no corregibles, relojes distintos,
pérdida de bloques/confirmaciones, colisiones, cancelación y calibración con fallo.
Son pruebas sintéticas: no demuestran alcance, silencio ni robustez en tus equipos.
Las pruebas Python de
API y laboratorio se ejecutan con `python -m pytest -q`.

### Laboratorio para la exposición

`/lab` muestra un tema a la vez, con un ejemplo editable y una frase breve para
explicarlo. El recorrido sigue cinco apartados del temario del curso:

1. **1.1 Componentes:** emisor, receptor, medio, código y protocolo.
2. **2.2 Medio no guiado:** sonido que viaja por el aire.
3. **3.2 Modulación digital:** FSK con dos tonos para representar los bits.
4. **2.3 Detección y corrección:** Hamming y comprobación CRC-16.
5. **2.4 Control de flujo:** un bloque por turno, confirmación y reintento.

Los ejemplos usan `acoustic.js` y `acoustic-link.js`, los mismos módulos del
chat. La simulación es local y acelerada; no reproduce sonido, no captura el
micrófono y no demuestra el alcance real. Permite corregir un bit, rechazar daño
mayor y perder un bloque para observar la retransmisión. La prueba física se
hace desde el chat. Pruebas: `node --test tests/test_lab_demo.cjs`.

El HTML y los controles del laboratorio anterior se conservan en `index.html`,
`styles.css` y `app.js`; sus opciones adicionales no forman parte del recorrido.

<details>
<summary>Documentación del laboratorio anterior</summary>

Proyecto escolar para la materia de **Telecomunicaciones**. Permite enviar y recibir mensajes de texto (UTF-8) entre dispositivos usando **ondas acústicas de alta frecuencia** (18.5/19.5 kHz por defecto) a través del **aire** como medio de transmisión no guiado. Su audibilidad depende del equipo y de la capacidad auditiva de cada persona.

Incluye un **panel de control tipo osciloscopio de laboratorio**, **canal simulado** con inyección de perturbaciones, backend real para PC (`sounddevice`), **puente móvil HTTPS** con **intercambio dinámico de rol (Emisor ↔ Receptor)** dentro de la misma aplicación para demostrar **Half-Duplex**, y un **proyecto Android (`android_app/`)** listo para compilar a `.apk`.

---

## 1. Arquitectura del Proyecto

```mermaid
flowchart LR
    UI["Panel Web Osciloscopio / Vista Móvil (/mobile)"] <-->|REST + WebSocket| SRV["Servidor FastAPI (app/server.py)"]
    SRV --> LINK["Capa de Enlace (link/): Tramas, VRC/LRC/CRC, Hamming, ARQ/GBN/SR"]
    LINK --> PHY["Capa Física (phy/): FSK Serie/Paralelo, Sync, Goertzel/FFT, Calibración"]
    PHY --> SIM["Backend Simulado (phy/channel.py)"]
    PHY --> SD["Backend PC (sounddevice_backend.py)"]
    PHY --> BR["Puente Móvil HTTPS/WS (browser_bridge.py)"]
```

### Estructura de carpetas
- `main.py`: Punto de entrada único (`--simulado`, `--https`, `--port`).
- `config.py`: Configuración centralizada (`TelecomConfig`, `PerturbationConfig`) y validación estricta (Nyquist, ventana ARQ, rangos).
- `phy/`: `fsk.py` (FSK serie/paralelo, Goertzel, FFT), `sync.py` (asíncrona, síncrona, isócrona y detección de preámbulo), `channel.py` (perturbaciones), `calibration.py` (barrido de frecuencias y curva BER vs. SNR).
- `link/`: `framing.py` (estructura de tramas), `error_detection.py` (VRC, LRC y CRC-8/16/32 implementados a mano), `hamming.py` (Hamming 7,4 y 8,4 SECDED a mano), `arq.py` (máquinas de estado y Stop-and-Wait / Go-Back-N / Rechazo Selectivo).
- `audio/`: Backends intercambiables (`simulated.py`, `sounddevice_backend.py`, `browser_bridge.py`).
- `app/`: Servidor FastAPI (`server.py`), generación de certificados HTTPS (`certs.py`) e interfaz web osciloscopio (`static/index.html`, `static/mobile.html`).
- `viz/`: Exportación de gráficas PNG estilo osciloscopio y reportes CSV (`plots.py`).
- `android_app/`: Proyecto Android (WebView + permisos de micrófono/audio) listo para generar el archivo `.apk`.
- `tests/`: Suite automática `pytest`.

---

## 2. Instalación y Ejecución

### 2.1 En PC (Windows / Linux / macOS)
Requiere **Python 3.10 o superior**.

```powershell
cd Proyecto-Telecomunicaciones
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # En Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

**Arranque rápido (modo simulado, sin hardware):**
```powershell
python main.py --simulado
```
Abre en el navegador: `http://127.0.0.1:8000`

**Arranque con HTTPS para conectar celulares (necesario para micrófono):**
```powershell
python main.py --https --port 8443
```
El programa genera automáticamente un certificado autofirmado en `certs/` e imprime la URL LAN, por ejemplo `https://192.168.1.50:8443/mobile`. En el celular, acepta la advertencia de certificado autofirmado (*Avanzado → Continuar*) y concede permiso de micrófono.

### 2.2 Compilar el ejecutable Android (`.apk`)
El proyecto incluye la carpeta `android_app/` configurada con permisos `RECORD_AUDIO`, `INTERNET` y `MODIFY_AUDIO_SETTINGS`, cargando `app/static/mobile.html`:
1. Abre la carpeta `android_app/` en **Android Studio** (o usa Gradle con Android SDK 34 instalado).
2. Ejecuta **Build → Build Bundle(s) / APK(s) → Build APK(s)** (o `./gradlew assembleDebug` en Linux/macOS/WSL con Android SDK).
3. Instala el `.apk` generado en tu celular vía USB con ADB:
   ```powershell
   adb install android_app\app\build\outputs\apk\debug\app-debug.apk
   ```

### 2.3 Solución de problemas comunes
- **El celular no detecta el ultrasonido (>18 kHz):** Muchos micrófonos y bocinas móviles atenúan fuertemente arriba de 18–20 kHz. Usa el botón **Calibrar Banda** o cambia a **Audible respaldo (1–4 kHz)** para demostrar el protocolo con total claridad.
- **El navegador móvil bloquea el micrófono:** Asegúrate de iniciar con `--https` y acceder usando `https://`, nunca `http://` por IP de red local.
- **Error de `sounddevice` en PC:** Usa el selector **Canal Simulado** (o arranca con `--simulado`) como plan B inmediato.

---

## 3. Guía de Uso del Panel de Control

- **⇄ Cambiar Rol (Emisor/Receptor):** Alterna el dispositivo entre Emisor y Receptor dentro de la misma aplicación para demostrar el funcionamiento **Half-Duplex**.
- **Sentido (`Simplex`, `Half-Duplex`, `Full-Duplex`):** En *Simplex* no hay retorno ACK/NAK (cualquier trama perdida se pierde definitivamente); en *Half-Duplex* los dispositivos se turnan la banda; en *Full-Duplex* los datos usan `freq_0/freq_1` y los ACK usan `ack_freq_0/ack_freq_1`.
- **Modo (`Serie`, `Paralelo`):** En *Serie* se envía 1 bit por símbolo; en *Paralelo* se envían 8 bits simultáneos sobre 8 portadoras distintas (8× más rápido, menor energía por tono).
- **Sincronización (`Asíncrona`, `Síncrona`, `Isócrona`):** Controla si cada byte lleva bits `Start(0)/Stop(1)`, si va como bloque continuo tras el preámbulo, o con intervalos de guarda fijos.
- **Detección / Corrección:** Permite comparar qué ocurre al apagar CRC o usar VRC frente a ruido, o activar Hamming + ARQ para ver corrección local sin retransmisión.
- **Perturbaciones y Escenarios:** Permiten simular ruido AWGN, atenuación, recorte, eco, pérdida de tramas y fallas puntuales (*Romper CRC*, *Perder ACK*, *Cortar a la mitad*).

---

## 4. Relación Técnica con los Temas de la Unidad

### 4.1 Sentidos de Transmisión (`link/arq.py`)
- **Simplex (SPX):** Flujo en un solo sentido (Emisor → Receptor), sin canal de retorno.
- **Half-Duplex (HDX):** Ambos dispositivos pueden emitir y recibir, pero **no simultáneamente**. En la app se demuestra con el botón **⇄ Cambiar Rol** y el protocolo Stop-and-Wait por turnos.
- **Full-Duplex (FDX):** Transmisión y recepción simultánea separando frecuencias (banda de datos + banda de ACK/NAK).

### 4.2 Modos de Transmisión (`phy/fsk.py`)
- **Serie:** Un bit tras otro por un único canal de frecuencia (`freq_0` / `freq_1`).
- **Paralelo:** Ocho bits simultáneos mediante multiplexación por división de frecuencia (8 portadoras ortogonales en `parallel_freqs`).

### 4.3 Transmisión Asíncrona, Síncrona e Isócrona (`phy/sync.py`)
- **Asíncrona:** Cada byte se encapsula con 1 bit de inicio (`0`) y 1 bit de parada (`1`) (20% de sobrecarga).
- **Síncrona:** Se envía un preámbulo de 16 bits (`10101010 11001100`) para recuperar el reloj y luego todo el bloque continuo.
- **Isócrona:** Mantiene intervalos de tiempo fijos y deterministas (`isochronous_gap_symbols`) entre caracteres.

### 4.4 Medios Guiados y No Guiados
- **Guiados:** Par trenzado, cable coaxial, fibra óptica (confinan la señal físicamente).
- **No guiados:** Satélites, estaciones terrenas, infrarrojo y, en este proyecto, **el aire** como medio acústico abierto sujeto a atenuación, reflexiones y ruido ambiental.

### 4.5 Perturbaciones: Ruido, Distorsión y Atenuación (`phy/channel.py`)
- **Atenuación ($\text{dB}$):** Pérdida de amplitud con la distancia:
  $$A_{\text{dB}} = 20 \log_{10}\left(\frac{V_{\text{in}}}{V_{\text{out}}}\right)$$
- **Relación Señal a Ruido ($\text{SNR}_{\text{dB}}$):**
  $$\text{SNR}_{\text{dB}} = 10 \log_{10}\left(\frac{P_{\text{señal}}}{P_{\text{ruido}}}\right)$$
- **Distorsión:** Deformación no lineal de la onda (simulada mediante recorte/saturación `clipping_threshold` y eco multicamino).

### 4.6 Detección de Errores (`link/error_detection.py`)
- **VRC (Paridad Vertical):** Agrega 1 bit por byte. Ejemplo para `'A'` (`01000001`, 2 unos): en paridad par el bit es `0`. Si cambian 2 bits (`01000010`), sigue habiendo 2 unos y **VRC no detecta el error**.
- **LRC (Paridad Longitudinal):** XOR columna a columna de todos los bytes. Ejemplo: `0xAA ^ 0xCC = 0x66`. Falla ante errores rectangulares de 4 bits.
- **CRC (Redundancia Cíclica):** División polinomial módulo 2 entre $G(x)$ (ej. CRC-16 `0x1021`: $x^{16}+x^{12}+x^5+1$). Detecta errores simples, dobles, impares y ráfagas de hasta $r$ bits.

### 4.7 Corrección de Errores (`link/arq.py`, `link/hamming.py`)
- **ARQ Stop-and-Wait:** Envía 1 trama y espera ACK antes de enviar la siguiente.
- **Go-Back-N:** Ventana deslizante $W < 2^k$. Si se pierde la trama $i$, el receptor descarta $i+1, i+2\dots$ y el emisor retrocede a $i$.
- **Rechazo Selectivo:** Ventana $W \le 2^{k-1}$. El receptor guarda tramas válidas fuera de orden y solo se retransmite la trama dañada.
- **Código Hamming y Distancia Hamming ($d_{\min}$):**
  - **Hamming (7,4):** $d_{\min} = 3 \implies$ detecta $d_{\min}-1 = 2$ errores y corrige $\lfloor(d_{\min}-1)/2\rfloor = 1$ error por cada 4 bits de datos.
  - **Hamming Extendido (8,4) SECDED:** Agrega paridad global $\implies d_{\min} = 4 \implies$ corrige 1 error y detecta 2 errores sin corregir en falso.

### 4.8 Interfaces (RS-232C, RS-449, X.21, X.22) — Solo Referencia Teórica
Este proyecto **no implementa** interfaces físicas seriales cableadas, pero la **capa física de audio (`phy/` + `audio/`)** cumple el mismo rol conceptual que **RS-232C**: adaptar los bits lógicos de la capa de enlace a señales físicas compatibles con el medio de transmisión.
- **RS-232C:** Estándar clásico punto a punto, señales desbalanceadas ($\pm 12\text{ V}$), bajas distancias (~15 m) y velocidades (< 20 kbps).
- **RS-449:** Evolución de RS-232C con señales diferenciales (RS-422/423), mayor inmunidad al ruido, mayor distancia (~1200 m) y mayor velocidad (hasta 2 Mbps).
- **X.21:** Interfaz síncrona digital de la ITU-T para redes públicas de datos con conector de 15 pines.
- **X.22:** Interfaz multiplexada para múltiples canales síncronos sobre un único enlace físico.

---

## 5. Fundamentos DSP: FSK, Nyquist, FFT y Goertzel

- **Teorema de Nyquist:** Para reconstruir una señal sin *aliasing*, la frecuencia de muestreo $f_s$ debe cumplir $f_s > 2 f_{\max}$. Con $f_s = 48\,\text{kHz}$, el límite teórico es $24\,\text{kHz}$ (por eso validamos $f < f_s/2$).
- **Baudios vs. Velocidad de transmisión (bps):** En FSK binario serie, 1 símbolo = 1 bit, así que $\text{bps} = \text{baudios}$. En **modo paralelo (8 tonos)**, 1 símbolo = 8 bits, por lo que $\text{bps} = 8 \times \text{baudios}$.
- **Goertzel vs. FFT:** La FFT calcula todo el espectro en $O(N \log N)$. El **filtro de Goertzel** evalúa únicamente las frecuencias portadoras conocidas ($f_0, f_1$) en $O(N)$, siendo más rápido para demodular en tiempo real.

---

## 6. Banco de Preguntas y Respuestas para la Exposición (25 Q&A)

1. **¿Por qué usan ultrasonido y dicen que es imperceptible por frecuencia y no por decibeles?** Porque los decibeles (dB) miden la *intensidad/amplitud* de la onda, mientras que el oído humano deja de percibir sonidos por encima de ~18–20 kHz debido a su *frecuencia* (Hz).
2. **¿Cuál es el medio de transmisión en este proyecto?** El aire, que es un medio **no guiado**.
3. **¿Cómo cumple el sistema con Half-Duplex?** Ambos dispositivos usan la misma banda de frecuencias por turnos (Emisor envía datos, Receptor responde ACK) y pueden intercambiar su rol dentro de la misma aplicación mediante el botón **⇄ Cambiar Rol**.
4. **¿Qué diferencia hay entre transmitir en Serie y en Paralelo aquí?** En serie se envía 1 bit por símbolo usando 1 par de frecuencias; en paralelo se transmiten 8 bits simultáneamente sobre 8 portadoras distintas.
5. **¿Por qué el modo Paralelo es más sensible al ruido?** Porque la amplitud máxima ($1.0$) debe repartirse entre 8 portadoras simultáneas, reduciendo la energía por bit.
6. **¿Qué diferencia práctica hay entre transmisión Asíncrona y Síncrona?** La asíncrona agrega bits de inicio/parada a cada byte (20% de sobrecarga), mientras que la síncrona envía un preámbulo de reloj una sola vez por bloque.
7. **¿Qué es la transmisión Isócrona?** Transmisión donde los caracteres se envían en ranuras de tiempo fijas y constantes.
8. **¿Qué limita la frecuencia máxima que podemos usar en un celular?** El teorema de Nyquist ($f < f_s/2$, típicamente < 22–24 kHz) y el filtro pasa-bajos físico de la bocina y micrófono del teléfono.
9. **¿Por qué existe un modo de calibración?** Porque cada modelo de celular atenúa distinto arriba de 18 kHz; la calibración barre frecuencias y recomienda la mejor banda (o el modo audible de respaldo).
10. **¿Por qué el ultrasonido se atenúa más rápido en el aire que el sonido audible?** Porque la absorción atmosférica del sonido crece aproximadamente con el cuadrado de la frecuencia ($f^2$).
11. **¿Por qué se usa el algoritmo de Goertzel en lugar de una FFT completa para demodular?** Porque solo necesitamos medir energía en 2 (o 8) frecuencias conocidas, lo cual toma $O(N)$ en lugar de $O(N \log N)$.
12. **¿Por qué CRC-16 detecta errores que VRC y LRC dejan pasar?** Porque VRC falla con cualquier número par de bits errados en un byte y LRC falla con errores rectangulares de 4 bits, mientras CRC realiza división polinomial sobre GF(2) detectando ráfagas de hasta 16 bits.
13. **¿Qué pasa si apagamos la detección de errores y enviamos por un canal ruidoso?** El receptor acepta tramas corruptas sin pedir retransmisión y muestra texto dañado o caracteres inválidos.
14. **¿Qué pasa si se pierde un ACK en Stop-and-Wait?** El emisor agota su temporizador (*timeout*) y retransmite la trama; el receptor la reconoce como duplicada por su número de secuencia.
15. **¿Cuál es la diferencia entre Go-Back-N y Rechazo Selectivo?** En Go-Back-N si falla la trama $i$ se retransmiten $i, i+1, i+2\dots$; en Rechazo Selectivo el receptor guarda las válidas posteriores y solo se retransmite la trama $i$.
16. **¿Por qué la ventana de Go-Back-N debe ser menor a $2^k$?** Para evitar ambigüedad entre tramas nuevas y retransmisiones cuando los números de secuencia dan la vuelta (wrap-around).
17. **¿Por qué la ventana de Rechazo Selectivo no debe superar $2^{k-1}$?** Porque el receptor acepta tramas fuera de orden dentro de su ventana; si fuera mayor a la mitad del espacio de secuencias, no distinguiría una trama nueva de una vieja repetida.
18. **¿Qué logra Hamming (7,4) que no logra CRC solo?** CRC solo *detecta* errores y obliga a retransmitir (ARQ); Hamming *corrige* 1 bit errado por palabra directamente en el receptor sin reenviar.
19. **¿Cuál es la ventaja de Hamming extendido (8,4) sobre (7,4)?** Aumenta la distancia Hamming de $d=3$ a $d=4$, permitiendo corregir 1 error y *detectar* 2 errores sin aplicar una corrección equivocada.
20. **¿Qué pasa si combinamos Hamming + ARQ?** Los errores de 1 bit se corrigen localmente sin latencia de reenvío, y los errores múltiples activan el ARQ para retransmitir.
21. **¿Cuál es la diferencia entre BER y FER?** BER (*Bit Error Rate*) es la proporción de bits errados; FER (*Frame Error Rate*) es la proporción de tramas que fallaron.
22. **¿Por qué el throughput efectivo es menor que la velocidad en baudios?** Por la sobrecarga de preámbulo, encabezados de trama, bits de paridad/CRC, bits de sincronización y retransmisiones ARQ.
23. **¿Por qué el proyecto requiere HTTPS para usar celulares?** Porque los navegadores modernos bloquean `getUserMedia()` (acceso al micrófono) en orígenes HTTP que no sean `localhost`.
24. **¿Por qué no implementamos RS-232C o X.21 en código?** Porque son estándares eléctricos/mecánicos cableados; en nuestro sistema la capa física de audio cumple el rol equivalente de interfaz hacia el medio.
25. **¿Qué pasa si el emisor se corta a la mitad de la transmisión?** La máquina de estados pasa a `ERROR` tras agotar los reintentos/aborto y muestra un mensaje claro junto con lo recibido hasta ese punto.

---

## 7. Tabla de Escenarios de Prueba

| Escenario | Configuración sugerida | Resultado esperado | Por qué ocurre |
| :--- | :--- | :--- | :--- |
| **Canal ideal** | HDX, CRC-16, Stop-and-Wait | 100% éxito, 0 retransmisiones | Sin perturbaciones ni pérdidas |
| **VRC vs 2 errores** | VRC par, sin ARQ, BER artificial | Algunas tramas pasan corruptas | VRC no detecta número par de errores |
| **Romper CRC** | Botón *Romper CRC* + Stop-and-Wait | 1 NAK/retransmisión, luego OK | CRC detecta el bit alterado y ARQ reenvía |
| **Perder ACK** | Botón *Perder ACK* + Stop-and-Wait | Timeout y retransmisión exitosa | El emisor no recibe ACK y reintenta |
| **Hamming 8,4** | Hamming (8,4) + ruido moderado | Bits corregidos sin reenviar | Síndrome corrige 1 bit por nibble |
| **Cortar a la mitad** | Botón *Cortar a la mitad* | Estado `ERROR`, texto parcial | La FSM aborta de forma controlada |

---

## 8. Limitaciones Conocidas y Mejoras Futuras

- **Respuesta en frecuencia de hardware móvil:** Muchos teléfonos atenúan severamente arriba de 18–20 kHz; usar el modo audible de respaldo (1–4 kHz) cuando la calibración lo indique.
- **Compilación de `.apk`:** Requiere Android Studio / Android SDK para empaquetar `android_app/` en binario `.apk` firmado.
- **Mejoras futuras:** Modulación OFDM o Chirp (CSS) para mayor alcance en aulas ruidosas y compilación nativa de DSP en Android vía Chaquopy.

</details>
