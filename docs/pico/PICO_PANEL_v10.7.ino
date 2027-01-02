// ============================================================================
// Panel de 30 teclas v10.7: UN solo .ino para las dos Pico. Panel independiente (sin cartucho).
// v10.7 (va con RP MIDI Studio 0.39.0): solo cambia la Pico 1 (la Pico 2 sigue con la v9.8).
//        - Botón METRÓNOMO (sin CONFIG, fuera de Multipistas) maneja el metrónomo de la RP con CC 109:
//          un toque = solo las luces (1); dos toques seguidos = luces y sonido, y otra vez dos toques = solo el sonido
//          (2); mantenido 3 s = todo apagado (3). La RP contesta con pitidos. En Multipistas sigue siendo el Clic.
//        - El sustain del piano ya no calla el metrónomo: la expresión (CC 11) del desvanecido iba a todos los canales
//          usados, también al 10 (clic y batería). Ahora solo a los canales con notas sostenidas.
//        - La tira del metrónomo marca siempre que la RP mande el compás (CC 114), sin depender de un ajuste del panel.
//        - TAP TEMPO más seguro: CONFIG y METRÓNOMO llegan juntos de la Pico 2; antes, si METRÓNOMO llegaba en la misma
//          vuelta que CONFIG, no contaba como golpe (y al soltar CONFIG dos veces rápido saltaba el pánico).
// v10.6 (va con RP MIDI Studio 0.38.0): solo cambia la Pico 1 (la Pico 2 sigue con la v9.8).
//        - TEMA mantenido 1 s y soltado (sin tocar tecla) = apaga por completo los 8 LEDs de abajo; un toque a TEMA
//          los vuelve a prender. TEMA + tecla sigue eligiendo el tema aunque se mantenga.
//        - TEMA dos toques seguidos = tema «al tocar» (se encienden al tocar las teclas).
//        - Sustain: se quitó el «eco» medio segundo después de soltar. Al terminar el desvanecido la expresión (CC 11)
//          volvía a 127 con las notas aún en su cola (release); ahora vuelve con la próxima nota o a los 5 s.
//        - Canal 10 en el split (BATERIA_15): toms de agudo a grave (48, 47, 43), igual que en las 30 y las 18.
//        - Los 8 LEDs de abajo tienen su propio brillo (de fábrica al máximo, más que el resto). La RP lo manda
//          desde la web con CC 122 (0-127) y se ve al instante; el panel lo guarda.
// v10.5 (va con RP MIDI Studio 0.37.0): solo cambia la Pico 1 (la Pico 2 sigue con la v9.8).
//        - TAP TEMPO: CONFIG + METRÓNOMO, golpeando METRÓNOMO al ritmo (4 golpes). Cada golpe manda CC 108 = 127
//          por el canal 16 y da un pitido; la RP calcula el tempo general y contesta con 2 pitidos (CC 121).
// v10.4 (va con RP MIDI Studio 0.36.0): solo cambia la Pico 1 (la Pico 2 sigue con la v9.8).
//        - Al encender siempre empieza en Do central: tecla 1 = nota 60 (octava y transposición en 0).
//        - Multipistas con las teclas (CC 120 de la RP): 0 = normal; 1 = PLATOS: las 30 teclas mandan su número
//          (0-29, canal 16) y no suenan; 2 = TECLAS: las 18 de abajo tocan el instrumento y las 12 de arriba siguen
//          mandando su número (son las órdenes). En canal 10 las 18 de abajo llevan la batería básica (BATERIA_18).
//        - El panel avisa su canal a la RP (CC 106 = canal - 1) al entrar a Multipistas y al cambiarlo.
//        - En Multipistas el botón METRÓNOMO manda CC 107 (Clic sí/no de la RP) en lugar de apagar los LEDs Beat,
//          y la tira del metrónomo marca el compás que manda la RP (CC 114) aunque los LEDs Beat estén apagados.
//        - Zumbador por orden de la RP (CC 121): 1-9 = pitidos, 10 = pitido largo.
//        - CC 117 suma 4 = esperando el plato (naranja intermitente) y 5 = Loop en el plato elegido (morado).
// v10.3 (va con RP MIDI Studio 0.35.0): solo cambia la Pico 1 (la Pico 2 sigue con la v9.8).
//        - Tema «al tocar»: los 8 LEDs de abajo ya no salen invertidos (el 1 está arriba a la izquierda, de frente).
//        - TEMA solo = siguiente tema ANIMADO (11-30); CONFIG + TEMA = siguiente tema FIJO (1-10).
//        - CONFIG + tecla 6 = siguiente modo de la RP (CC 105); antes cambiaba DAC / BLE / USB.
//        - Tira del metrónomo: si no marca, muestra el modo de la RP en azul (Sintetizador 1, Estilos 1+2,
//          Looper 1-3, Sampler 1+3, Multipistas las 4, Caja de ritmos 1+4). CC 116 acepta 0-5.
//        - Tira de estado: señales con las 4 luces (CONFIG verde rápido, grabar acorde morado, esperando tecla
//          naranja, CC 117 de la RP: listo para grabar rojo parpadeando, grabando rojo fijo, reproduciendo verde).
//        - Canal 10: toms al revés en las teclas 8-12 (50, 48, 47, 45, 43: el más grave a la derecha).
// v10.2 (va con RP MIDI Studio 0.34.0): dos señales de la RP por el UART (GP18), al máximo de brillo:
//        - CC 118 (canal 16, cada 2 s mientras la RP está lista para sonar): cuando empieza a llegar, los 8 LEDs de
//          abajo parpadean en blanco 5 s = ya se puede tocar. Si deja de llegar 6 s, la próxima vez vuelve a avisar.
//        - CC 119 (último paso del apagado de la RP): las 8 luces de arriba (tira del metrónomo + tira de estado)
//          parpadean en rojo hasta quitar la corriente o hasta que la RP vuelva a encender.
//        - El botón de la Pico 2 GP21 (el antiguo BATOCERA) ahora es GIRAR, igual que el de la Pico 1 GP15
//          (con CONFIG = 2 jugadores). La Pico 2 no cambia: sigue con la v9.8.
// v10.1: enlace con la RP por UART (115200 baudios, GND común): GP22 (TX) -> GPIO15 (RX, pin 10) de la RP con TODO
//        el MIDI, también el canal 16 (APAGAR, volumen); GP18 (RX) <- GPIO14 (TX, pin 8) de la RP con las luces y
//        avisos (modo, barra, tempo, Estilos). Se quita el pedal (GP18). Por USB sigue saliendo igual (PC/celular).
// v10.0: 4 teclas de la Pico 2 se pasan a la Pico 1 porque sus GPIO están dañados en la Pico 2 (GP1, GP12,
//        GP13 y GP14). Tecla 17 -> Pico 1 GP19, tecla 28 -> GP20, tecla 29 -> GP21, tecla 30 -> GP26.
//        Queda un solo pedal (GP18); los pedales 2 y 3 se quitan (sus ajustes guardados se conservan, sin uso).
//        GP26 deja de ser el RX del ESP32: el ESP aún recibe las notas por GP22, pero no puede contestar.
//        La Pico 1 no hace caso a esas 4 teclas si llegan de la Pico 2. La Pico 2 no cambia (sirve la v9.8).
// v9.9 (va con RP MIDI Studio 0.32.0, solo lo musical): se quitaron Batocera y el modo mando Bluetooth. BATOCERA al
//       encender ya no cambia nada (el panel siempre es MIDI), CONFIG + BATOCERA no hace nada y el botón BATOCERA
//       solo da 4 pitidos. Al encender siempre empieza en el canal 10. La Pico 2 no cambia (sirve la v9.8).
// v9.8: METRÓNOMO pasa a GP15 (pin 20) en la Pico 2 (GP16, GP18, GP20 y GP22 no responden en esa placa).
// v9.7: Pico 2: TEMA GP28 (pin 34), BATOCERA GP21 (pin 27), METRÓNOMO GP22 (pin 29). CONFIG y APAGAR igual.
// v9.6: TEMA pasa de GP15 a GP16 en la Pico 2 (pin físico 21). GP15 queda libre.
// v9.5: BATOCERA pasa de GP16 a GP20 en la Pico 2 (pin físico 26). Lo demás igual.
// v9.4: - Cadena de LEDs en el orden físico del cajón: 1-8 abajo, 9-12 metrónomo (tira de arriba),
//         13 AVISO, 14 BATOCERA, 15 MANDO BT, 16 MUSICAL (tira del lado).
//       - LED MUSICAL con un color por modo de la RP (CC 116 del canal 16): Sintetizador verde, Estilos naranja,
//         Looper rojo, Sampler amarillo, Multipistas rosa.
//       - GIRAR = 90º en sentido ANTIhorario. En vertical las tiras cambian de papel: la que queda arriba hace de
//         metrónomo y la que queda al lado muestra los modos.
//       - TEMA + tecla elige el tema de los 8 LEDs de abajo: teclas 1-10 colores fijos, 11-30 mezclas y
//         animaciones (la 14 = «al tocar»: se encienden al tocar las teclas). TEMA solo = el siguiente tema.
// v9.3 (versión cajón: la RP va dentro del panel, sin pantallita):
//       - Barra de 5 botones en la Pico 2: TEMA GP28, BATOCERA GP21, CONFIG GP17, METRÓNOMO GP15 (v9.8), APAGAR GP19.
//         El CONFIG de la Pico 1 (GP19) se quitó.
//       - BATOCERA apretado al encender: la Pico 1 se presenta como «RP-PANEL-30 Mandos» (2 mandos USB: jugador 1
//         = columnas 1-3, jugador 2 = columnas 4-6, 15 botones cada uno) y la RP, al verlo, salta a Batocera.
//         Nada va soldado a la RP: todo pasa por el USB del panel.
//       - CONFIG + BATOCERA: modo musical <-> modo mando Bluetooth (la RP manda los botones como 2 mandos BT).
//       - BATOCERA dentro de Batocera = reinicia la RP en el modo musical.
//       - APAGAR 10 s = apagado seguro en los 3 modos (pita cada segundo; soltar antes cancela). En Batocera las
//         órdenes van como botones 30 y 31 del mando 1 (las atiende rp-ordenes.py dentro de Batocera).
//       - 16 LEDs: AVISO, Beat 1-4, MUSICAL, MANDO BT, BATOCERA y 8 abajo con temas de color (botón TEMA).
//       - METRÓNOMO prende / apaga los LEDs Beat. Canal 10 de fábrica. La RP muestra en los 8 LEDs de abajo
//         el progreso de la instalación de Batocera (CC 115 del canal 16).
// v9.2: ESP32-S3 + DAC (por ahora sin uso en la versión cajón), botón GIRAR, modo 2 jugadores.
// Arduino IDE: placa "Raspberry Pi Pico" (arduino-pico de Earle Philhower), Tools > USB Stack = "Adafruit TinyUSB".
// Librerías: Adafruit TinyUSB, EEPROM (vienen con la placa) y Adafruit NeoPixel (Administrador de bibliotecas).
//
// ANTES DE SUBIRLO elige el papel de esta Pico:
//   ROL_PICO 1 -> Pico de ABAJO (teclas 1 a 15). Su USB va al hub de la RP: MIDI USB («RP-PANEL-30») o los
//                 2 mandos en Batocera, y la corriente de todo el panel. Lleva GIRAR, los 3 pedales, los 16 LEDs,
//                 el zumbador y el enlace al ESP32.
//   ROL_PICO 2 -> Pico de ARRIBA (teclas 16 a 30) + la barra de 5 botones.
//                 Se alimenta de la Pico 1 (VSYS con VSYS y GND con GND); su USB queda libre.
//
// Panel de 6 columnas × 5 filas: la tecla física 0 es la de abajo a la izquierda y se sube por filas de 6.
// Config sostenido + tecla = función (ver NOTAS_PANEL_v9.0.md). Las funciones se quedan en su botón físico aunque
// gires el teclado; las notas sí giran (la primera nota queda siempre abajo a la izquierda).
// ============================================================================
#define ROL_PICO 1

#include <Arduino.h>
#include <SerialPIO.h>

// ---------------------------------------------------------------- enlace entre las dos Pico
// Cruce (igual que en la v8.1): Pico 2 GP26 (TX) -> Pico 1 GP28 (RX); Pico 1 GP27 (TX) -> Pico 2 GP27 (RX).
const unsigned long BAUDIOS = 230400;
const int N_LOCAL = 15;                     // teclas de cada Pico: GP0 a GP14
const unsigned long DEBOUNCE_MS = 5;

#if ROL_PICO == 2
// ============================================================================ PICO 2: teclas 16-30 + barra de 5
SerialPIO enlace(26, 27, 32);
const int N_EXTRA = 5;
const int PIN_EXTRA[N_EXTRA] = {28, 21, 17, 15, 19};   // TEMA, BATOCERA, CONFIG, METRÓNOMO, APAGAR (a GND)
// v9.8: GP16, GP18, GP20 y GP22 sin usar (no responden en esta Pico 2).
bool estable[N_LOCAL + N_EXTRA], crudo[N_LOCAL + N_EXTRA];
unsigned long t_cambio[N_LOCAL + N_EXTRA];
unsigned long ultimo_latido = 0;
bool batocera = false;
uint8_t rx_cmd = 0;

int pin_de(int i) { return i < N_LOCAL ? i : PIN_EXTRA[i - N_LOCAL]; }

void latido() {                                         // 0xFE + 1 si se arrancó en Batocera
    uint8_t m[2] = {0xFE, (uint8_t)(batocera ? 1 : 0)};
    enlace.write(m, 2);
}

void setup() {
    for (int i = 0; i < N_LOCAL + N_EXTRA; i++) { pinMode(pin_de(i), INPUT_PULLUP); estable[i] = false; crudo[i] = true; t_cambio[i] = 0; }
    delay(15);
    batocera = !digitalRead(PIN_EXTRA[1]);              // BATOCERA apretado al encender
    enlace.begin(BAUDIOS);
    pinMode(LED_BUILTIN, OUTPUT);
    if (batocera) estable[N_LOCAL + 1] = true;          // ese toque de encender no cuenta como botón
    latido();
}

void loop() {
    unsigned long now = millis();
    for (int i = 0; i < N_LOCAL + N_EXTRA; i++) {
        bool r = digitalRead(pin_de(i));
        if (r != crudo[i]) { crudo[i] = r; t_cambio[i] = now; }
        unsigned long rebote = i < N_LOCAL ? DEBOUNCE_MS : 20;
        if (now - t_cambio[i] > rebote && (!r) != estable[i]) {
            estable[i] = !r;
            uint8_t m[2] = {(uint8_t)(estable[i] ? 0xF1 : 0xF0), (uint8_t)i};   // 0..14 teclas, 15..19 barra
            enlace.write(m, 2);
        }
    }
    // Órdenes de la Pico 1: 0xE2 0 = volver al modo musical (Batocera -> musical)
    while (enlace.available()) {
        uint8_t b = enlace.read();
        if (b >= 0xE0) { rx_cmd = b; continue; }
        if (rx_cmd == 0xE2) batocera = false;
        rx_cmd = 0;
    }
    if (now - ultimo_latido > 250) {                    // latido: la Pico 1 sabe que la Pico 2 está viva
        latido();
        ultimo_latido = now;
        digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
    }
}

#else
// ============================================================================ PICO 1: todo el panel
#include <Adafruit_TinyUSB.h>
#include <Adafruit_NeoPixel.h>
#include <EEPROM.h>

#define NOMBRE_DISPOSITIVO "RP-PANEL-30"
Adafruit_USBD_MIDI usb_midi;
SerialPIO enlace(27, 28, 64);               // TX=GP27 -> GP27 de la Pico 2, RX=GP28 <- GP26 de la Pico 2

// ---------------------------------------------------------------- pines de la Pico 1
const int PIN_PEDAL[3] = {-1, -1, -1};      // v10.1: sin pedales (GP18 es el RX del UART de la RP)
const int PIN_GIRAR = 15;                   // v9.2: botón GIRAR a GND
const int PIN_WS2812 = 16;                  // cadena de 16 WS2812: DIN al GP16 (330 ohm), 5 V del cargador (1000 uF), GND común
const int PIN_ZUMBADOR = 17;                // zumbador activo de 2 patas: roja al GP17, negra a GND
const int PIN_ESP_TX = 22;                  // v10.1: GP22 -> GPIO15 (RX, pin 10) de la RP (antes al ESP32-S3)
const int PIN_RP_RX = 18;                   // v10.1: GP18 <- GPIO14 (TX, pin 8) de la RP: luces y avisos (era el pedal)
// v10.0: GP26 ya no es el RX del ESP32 (ahora es la tecla 30): el enlace al ESP solo manda
// v10.0: teclas de la Pico 2 con el GPIO dañado que ahora lee la Pico 1 (número de tecla física 0..29)
const int N_MOVIDAS = 4;
const int MOVIDA_TECLA[N_MOVIDAS] = {16, 27, 28, 29};   // teclas 17, 28, 29 y 30 (contando desde 1)
const int MOVIDA_PIN[N_MOVIDAS]   = {19, 20, 21, 26};   // GPIO de la Pico 1
bool es_movida(int t) { for (int i = 0; i < N_MOVIDAS; i++) if (MOVIDA_TECLA[i] == t) return true; return false; }
const unsigned long BAUDIOS_ESP = 115200;

// v9.4: cadena de LEDs en el orden físico: 0..7 = abajo, 8..11 = tira de arriba (izquierda a derecha),
// 12..15 = tira del lado (de arriba hacia abajo). Con el panel derecho: arriba = Beat 1-4; lado = AVISO, BATOCERA,
// MANDO BT, MUSICAL. Girado (vertical) se intercambian, ver led_beat() y led_modo().
const int N_LEDS = 16, LED_ABAJO = 0, N_ABAJO = 8, LED_TIRA_ARRIBA = 8, LED_TIRA_LADO = 12;
enum LedModo { LM_AVISO = 0, LM_BATOCERA = 1, LM_MANDO = 2, LM_MUSICAL = 3 };
Adafruit_NeoPixel led(N_LEDS, PIN_WS2812, NEO_GRB + NEO_KHZ800);
SerialPIO esp(PIN_ESP_TX, PIN_RP_RX, 256);   // v10.1: TX GP22 -> RP GPIO15, RX GP18 <- RP GPIO14

enum Modo : uint8_t { MODO_DAC = 0, MODO_BLE = 1, MODO_USB = 2 };
// v9.3: qué hace el panel. Batocera se decide al encender (botón BATOCERA en la Pico 2).
enum Sistema : uint8_t { SIS_MUSICAL = 0, SIS_MANDO = 1, SIS_BATOCERA = 2 };
uint8_t sistema = SIS_MUSICAL;
// v9.4: temas de los 8 LEDs de abajo = TEMA + tecla N (tema N-1): 0-9 fijos, 10-29 mezclas y animaciones, 30 apagado
const int N_TEMAS = 31, TEMA_TOCAR = 13, TEMA_APAGADO = 30;
// Color del LED MUSICAL según el modo de la RP (CC 116): Sintetizador, Estilos, Looper, Sampler, Multipistas
uint8_t modo_rp = 0;
uint8_t rec_rp = 0;                         // v10.3: CC 117 (estado de grabación de la RP)

// v9.3: 2 mandos USB para Batocera (32 botones + cruceta; se usan 15 por jugador)
uint8_t const desc_mando[] = {TUD_HID_REPORT_DESC_GAMEPAD()};
Adafruit_USBD_HID mando_usb[2];
uint32_t botones[2] = {0, 0};
bool mando_sucio[2] = {false, false};

const int N_KEYS = 30;
const int N_PED = 3;
const int MAX_NOTAS = 4;
const uint8_t CANAL_RP = 16;                // canal para hablar con la RP (no suena)

// ---------------------------------------------------------------- funciones (Config + tecla física)
enum Fun : uint8_t {
    F_NADA, F_OCT_I_M, F_OCT_I_P, F_ARP, F_OCT_D_M, F_OCT_D_P, F_MODO,
    F_TR_I_M, F_TR_I_P, F_RASGUEO, F_TR_D_M, F_TR_D_P, F_LAYER,
    F_VOL_M, F_VOL_P, F_SUS_M, F_SUS_P, F_CANAL, F_ESCALA,
    F_SPLIT, F_ACORDE, F_GRABAR, F_GIRAR, F_GUARDAR, F_CARGAR,
    F_LED, F_ZUMB, F_FUERZA_M, F_FUERZA_P, F_HUMANIZAR, F_BLOQUEO,
    F_PEDAL_SUSTAIN, F_TOTAL
};
// Fila de abajo primero (tecla física 0 = abajo a la izquierda).
const uint8_t FUN_TECLA[N_KEYS] = {
    F_OCT_I_M, F_OCT_I_P, F_ARP,     F_OCT_D_M, F_OCT_D_P, F_MODO,
    F_TR_I_M,  F_TR_I_P,  F_RASGUEO, F_TR_D_M,  F_TR_D_P,  F_LAYER,
    F_VOL_M,   F_VOL_P,   F_SUS_M,   F_SUS_P,   F_CANAL,   F_ESCALA,
    F_SPLIT,   F_ACORDE,  F_GRABAR,  F_GIRAR,   F_GUARDAR, F_CARGAR,
    F_LED,     F_ZUMB,    F_FUERZA_M, F_FUERZA_P, F_HUMANIZAR, F_BLOQUEO};

// ---------------------------------------------------------------- 30 escalas (Config + Escala, tecla 1 a 30)
struct Escala { uint8_t n; uint8_t g[12]; };
const Escala ESCALAS[30] = {
    {12, {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}},  // 1 Cromática
    {7, {0, 2, 4, 5, 7, 9, 11}},                    // 2 Mayor
    {7, {0, 2, 3, 5, 7, 8, 10}},                    // 3 Menor natural
    {7, {0, 2, 3, 5, 7, 8, 11}},                    // 4 Menor armónica
    {7, {0, 2, 3, 5, 7, 9, 11}},                    // 5 Menor melódica
    {5, {0, 2, 4, 7, 9}},                           // 6 Pentatónica mayor
    {5, {0, 3, 5, 7, 10}},                          // 7 Pentatónica menor
    {6, {0, 3, 5, 6, 7, 10}},                       // 8 Blues menor
    {6, {0, 2, 3, 4, 7, 9}},                        // 9 Blues mayor
    {7, {0, 2, 3, 5, 7, 9, 10}},                    // 10 Dórica
    {7, {0, 1, 3, 5, 7, 8, 10}},                    // 11 Frigia
    {7, {0, 2, 4, 6, 7, 9, 11}},                    // 12 Lidia
    {7, {0, 2, 4, 5, 7, 9, 10}},                    // 13 Mixolidia
    {7, {0, 1, 3, 5, 6, 8, 10}},                    // 14 Locria
    {7, {0, 1, 4, 5, 7, 8, 10}},                    // 15 Frigia dominante (flamenca)
    {7, {0, 1, 4, 5, 7, 8, 11}},                    // 16 Doble armónica (árabe)
    {7, {0, 2, 3, 6, 7, 8, 11}},                    // 17 Húngara menor
    {7, {0, 1, 4, 5, 6, 8, 11}},                    // 18 Persa
    {5, {0, 1, 5, 7, 8}},                           // 19 Japonesa (In)
    {5, {0, 2, 3, 7, 8}},                           // 20 Hirajoshi
    {5, {0, 2, 4, 7, 9}},                           // 21 China (gong)
    {5, {0, 1, 3, 7, 8}},                           // 22 Pelog
    {6, {0, 2, 4, 6, 8, 10}},                       // 23 Tonos enteros
    {8, {0, 2, 3, 5, 6, 8, 9, 11}},                 // 24 Disminuida (tono-semitono)
    {8, {0, 1, 3, 4, 6, 7, 9, 10}},                 // 25 Disminuida (semitono-tono)
    {8, {0, 2, 4, 5, 7, 8, 9, 11}},                 // 26 Bebop mayor
    {8, {0, 2, 4, 5, 7, 9, 10, 11}},                // 27 Bebop dominante
    {7, {0, 2, 4, 6, 7, 9, 10}},                    // 28 Lidia dominante
    {7, {0, 1, 3, 4, 6, 8, 10}},                    // 29 Alterada
    {6, {0, 3, 4, 7, 9, 10}},                       // 30 Hexatónica de blues/country
};

// ---------------------------------------------------------------- batería (canal 10)
// 30 percusiones en todo el panel (orden de las notas: la 1 abajo a la izquierda, filas de 6).
const uint8_t BATERIA_30[N_KEYS] = {
    36, 38, 37, 42, 44, 46,      // bombo, tarola, aro, hi-hat cerrado, hi-hat pedal, hi-hat abierto
    40, 50, 48, 47, 45, 43,      // v10.3: tarola 2, tom agudo, tom medio 2, tom medio, tom grave, tom piso 2
    62, 63, 64, 60, 61, 75,      // conga muda, conga abierta, tumba, bongó agudo, bongó grave, claves
    65, 66, 56, 73, 74, 69,      // timbal agudo, timbal grave, cencerro, güiro corto, güiro largo, güira
    49, 57, 51, 53, 55, 71};     // crash 1, crash 2, ride, campana ride, splash, pito
// v10.4: 18 percusiones básicas para las 3 filas de abajo en Multipistas (canal 10).
const uint8_t BATERIA_18[18] = {
    36, 38, 37, 42, 44, 46,      // bombo, tarola, aro, hi-hat cerrado, hi-hat pedal, hi-hat abierto
    40, 50, 48, 47, 45, 43,      // tarola 2, tom agudo, tom medio 2, tom medio, tom grave, tom piso 2
    49, 57, 51, 53, 55, 39};     // crash 1, crash 2, ride, campana ride, splash, palmas
// 15 percusiones en una mitad del split (filas de 3, la 1 abajo a la izquierda de esa mitad).
const uint8_t BATERIA_15[15] = {
    36, 38, 42,                  // bombo, tarola, hi-hat cerrado
    37, 40, 35,                  // aro, tarola 2, bombo 2
    48, 47, 43,                  // v10.6: tom agudo, tom medio, tom grave (de agudo a grave, como en las otras)
    44, 46, 59,                  // hi-hat pedal, hi-hat abierto, ride 2
    49, 51, 57};                 // crash, ride, crash 2

// ---------------------------------------------------------------- ajustes que se guardan
struct Ajustes {
    uint8_t canal = 10;          // 1..16 (v9.3: canal 10 de fábrica)
    uint8_t escala = 0;          // 0..29
    int8_t oct[2] = {0, 0};      // por mitad (izquierda, derecha); sin split se mueven juntas
    int8_t tr[2] = {0, 0};
    uint8_t sustain = 0;         // pasos de 0,4 s (0 = apagado, máx. 25 = 10 s)
    uint8_t giro = 0;            // 0 = horizontal (6 col x 5 filas), 1 = vertical (v9.4: girado 90º antihorario)
    uint8_t acorde = 1;          // modo acorde encendido
    uint8_t split = 0;           // 0 = sin split, 1..10 = tecla elegida
    uint8_t split_canal = 2;     // canal elegido para las opciones 9 y 10 (batería + canal)
    uint8_t layer = 0;           // 0 = sin layer, si no el canal 1..16
    uint8_t fuerza = 100;        // velocidad de las notas
    uint8_t humanizar = 0;
    uint8_t rasgueo = 0;         // 0..4
    uint8_t arp = 0;             // 0..5
    uint8_t led_on = 1;
    uint8_t zumb_on = 1;
    uint8_t pedal_fun[N_PED] = {F_PEDAL_SUSTAIN, F_NADA, F_NADA};
    // v9.2 (al final para que los respaldos v9.1 sigan sirviendo)
    uint8_t dos = 0;             // modo 2 jugadores
    uint8_t canal2 = 2;          // canal del jugador 2
    uint8_t modo = MODO_DAC;     // DAC, BLE o solo USB
    // v9.3
    uint8_t marca93 = 0x93;      // si no está, es una EEPROM de antes: canal 10 una vez y valores nuevos
    uint8_t tema = 0;            // tema de los 8 LEDs de abajo
    uint8_t metro_on = 1;        // LEDs Beat encendidos
    // v9.4
    uint8_t marca94 = 0x94;      // si no está, el tema viene numerado como en la v9.3
    // v10.6
    uint8_t marca106 = 0xA6;     // si no está, brillo de abajo al máximo y LEDs de abajo prendidos
    uint8_t brillo_abajo = 255;  // brillo propio de los 8 LEDs de abajo (0-255)
    uint8_t abajo_apagado = 0;   // TEMA mantenido: los 8 LEDs de abajo apagados por completo
};
Ajustes aj;

struct Acorde { uint8_t n; uint8_t notas[MAX_NOTAS]; };
const int N_DEST = N_KEYS + N_PED;          // teclas + pedales que pueden llevar un acorde

// Distribución de la EEPROM (4 KB)
const uint16_t MAGIA = 0x9A30;
const int EE_MAGIA = 0, EE_AJUSTES = 4, EE_MEMORIAS = 64, MEM_TAM = 40, N_MEM = 16;
const int EE_ACORDES = EE_MEMORIAS + N_MEM * MEM_TAM;                     // 704
const int EE_FIN = EE_ACORDES + 16 * N_DEST * (int)sizeof(Acorde);         // 704 + 16*33*5 = 3344
static_assert(sizeof(Ajustes) <= EE_MEMORIAS - EE_AJUSTES, "Ajustes no caben");
static_assert(sizeof(Ajustes) <= MEM_TAM - 2, "Memoria no cabe");
static_assert(EE_FIN <= 4096, "La EEPROM no alcanza");

Acorde acordes[16][N_DEST];                 // todos los canales en RAM (2,6 KB)

// ---------------------------------------------------------------- estado
bool tecla[N_KEYS + N_PED];                 // apretada ahora (teclas físicas 0..29, pedales 30..32)
bool pico2_viva = false;
unsigned long pico2_t = 0;

bool config_abajo = false, config_uso = false;  // config_uso = se usó con otra tecla (no cuenta como toque)
unsigned long config_t = 0, config_ultimo_toque = 0;
bool config_ignorar = false;                // v9.2: Config apretado al encender (Wi-Fi): no cuenta hasta soltarlo
bool wifi = false;                          // v9.2: se pidió el Wi-Fi del ESP al encender
bool ble_conectado = false;                 // v9.2: el ESP avisa si hay un equipo conectado por BLE
unsigned long esp_t = 0;                    // última vez que el ESP habló
uint8_t beat = 0;                           // v9.2: tiempo actual 1..4 (0 = sin metrónomo)
unsigned long beat_t = 0;                   // cuándo llegó ese tiempo
int reloj_pulsos = -1;                      // reloj MIDI (24 por negra); -1 = parado
bool estilos = false;                       // la RP está en Estilos «solo acordes»: las teclas mandan su número
uint8_t multi = 0;                          // v10.4: Multipistas de la RP (CC 120): 0 normal, 1 platos, 2 teclas
const int MULTI_TECLAS = 18;                // v10.4: las 3 filas de abajo son platos o instrumento
float tempo = 120.0;

uint8_t espera = F_NADA;                    // función de dos tiempos esperando la tecla (Canal, Escala, Split…)
unsigned long espera_t = 0;
uint8_t espera_pedal = 255;                 // Config + pedal: la siguiente tecla de función se asigna al pedal

bool grabando = false;
int graba_dest = -1;
Acorde graba;
unsigned long grabar_abajo_t = 0;
bool grabar_borrado = false;

bool bloqueo = false;

// Notas que suenan por tecla, para soltarlas igual aunque cambie algo mientras tanto
struct Sonando { uint8_t n; uint8_t nota[MAX_NOTAS * 2]; uint8_t canal[MAX_NOTAS * 2]; };
Sonando sonando[N_KEYS + N_PED];

// Sustain propio: notas que siguen después de soltar y se desvanecen
const int MAX_SUS = 48;
uint8_t sus_nota[MAX_SUS], sus_canal[MAX_SUS];
int sus_n = 0;
unsigned long sus_inicio = 0;
bool sus_corriendo = false;
uint16_t canales_usados = 0;
uint8_t ultimo_expr = 127;
bool pedal_sustain = false;

// Rasgueo: notas pendientes con su hora
struct Pendiente { unsigned long t; uint8_t nota, canal, vel; };
const int MAX_PEND = 32;
Pendiente pend[MAX_PEND];
int pend_n = 0;

// Arpegiador
uint8_t arp_nota[24], arp_canal[24];
int arp_n = 0, arp_pos = 0;
unsigned long arp_t = 0;
int arp_sonando = -1;
uint8_t arp_sonando_canal = 0;

// Orden de las notas según el giro (se recalcula al girar)
uint8_t orden[N_KEYS];                      // tecla física -> número de nota 0..29 (0 = abajo a la izquierda)
uint8_t orden_mitad[N_KEYS];                // tecla física -> número de nota dentro de su mitad 0..14
uint8_t mitad_de[N_KEYS];                   // 0 = izquierda (columnas 1-3), 1 = derecha (columnas 4-6)
uint8_t jugador_de[N_KEYS];                 // v9.2: 0 = jugador 1 (abajo), 1 = jugador 2 (arriba, de frente)
uint8_t orden_jug[N_KEYS];                  // v9.2: número de nota dentro del área de su jugador

bool ee_sucio = false;
unsigned long ee_t = 0;
void guardar_pronto() { ee_sucio = true; ee_t = millis(); }

// v9.3: estado nuevo
bool extra[5];                              // barra de 5 botones de la Pico 2 (0 TEMA, 1 BATOCERA, 2 CONFIG, 3 METRO, 4 APAGAR)
unsigned long apagar_t = 0;                 // cuándo se apretó APAGAR (0 = suelto)
int apagar_seg = 0;
bool apagado_pedido = false;
unsigned long rp_dormida_t = 0;             // desde cuándo la RP no atiende el USB (0 = atiende)
bool reiniciando = false;                   // Batocera -> musical en curso
unsigned long reinicio_t = 0;
int progreso = -1;                          // instalación de Batocera: 0..100, 120 = bien, 121 = falló, -1 = nada
unsigned long progreso_t = 0;
unsigned long aviso_t = 0;                  // destello del AVISO al cambiar de modo
uint32_t aviso_color = 0;
unsigned long arranque_t = 0;
// v9.4
bool tema_uso = false;                      // se usó TEMA + tecla (al soltar TEMA no pasa al siguiente)
unsigned long tema_abajo_t = 0;             // v10.6: cuándo se apretó TEMA (mantenido 1 s = apagar los de abajo)
unsigned long tema_solto_t = 0;             // v10.6: primer toque esperando un segundo (dos toques = «al tocar»)
bool tema_doble = false;                    // v10.6: este toque es el segundo
unsigned long metro_abajo_t = 0, metro_solto_t = 0;   // v10.7: toques del botón METRÓNOMO (fuera de Multipistas)
bool metro_doble = false, metro_largo = false;
const unsigned long METRO_LARGO_MS = 3000;
const unsigned long TEMA_LARGO_MS = 1000, TEMA_DOBLE_MS = 400;
bool tecla_ignorar[N_KEYS];                 // tecla usada con TEMA: al soltarla no hace nada
uint8_t toque_v[8];                         // tema «al tocar»: brillo de cada LED de abajo (baja solo)
uint16_t toque_h[8];                        // y su color
// v10.2: señales de la RP
bool rp_lista = false;                      // llega el CC 118 de la RP (lista para sonar)
unsigned long rp_lista_t = 0;               // último CC 118
unsigned long blanco_t = 0;                 // cuándo empezó el parpadeo blanco de abajo (0 = nada)
bool rp_apagada = false;                    // llegó el CC 119: la RP ya se apagó
const unsigned long BLANCO_MS = 5000, LISTA_PERDIDA_MS = 6000;

// ---------------------------------------------------------------- avisos: LED y zumbador
unsigned long beep_fin = 0;
int beep_rep = 0;
unsigned long beep_sig = 0;
void pitido(int veces = 1, int ms = 60) {
    if (!aj.zumb_on) return;
    beep_rep = veces;
    beep_sig = millis();
    beep_fin = 0;
    (void)ms;
}
void atender_pitido(unsigned long now) {
    if (beep_fin && now >= beep_fin) { digitalWrite(PIN_ZUMBADOR, LOW); beep_fin = 0; beep_sig = now + 80; }
    if (!beep_fin && beep_rep > 0 && now >= beep_sig) {
        digitalWrite(PIN_ZUMBADOR, HIGH);
        beep_fin = now + 60;
        beep_rep--;
    }
}
void pitido_largo() {
    if (!aj.zumb_on) return;
    digitalWrite(PIN_ZUMBADOR, HIGH);
    beep_fin = millis() + 600;
    beep_rep = 0;
}

// v10.6: los 8 LEDs de abajo con su propio brillo (no el general): se escriben directo en el búfer.
void pixel_crudo(int i, uint8_t r, uint8_t g, uint8_t b);
void abajo_pixel(int i, uint32_t c) {
    uint16_t b = aj.abajo_apagado ? 0 : aj.brillo_abajo;
    pixel_crudo(LED_ABAJO + i, (uint8_t)(((c >> 16) & 255) * b / 255), (uint8_t)(((c >> 8) & 255) * b / 255),
                (uint8_t)((c & 255) * b / 255));
}

// v9.3: los 8 LEDs de abajo. Con una instalación en curso hacen de barra de progreso.
void pintar_abajo(unsigned long now) {
    if (progreso >= 0 && now - progreso_t > 120000UL && progreso <= 100) progreso = -1;   // la RP se calló
    if (progreso >= 0 && aj.led_on) {
        for (int i = 0; i < N_ABAJO; i++) {
            uint32_t c = 0;
            if (progreso == 120) c = led.Color(0, 200, 0);                               // terminó bien
            else if (progreso == 121) c = ((now / 300) % 2) ? led.Color(255, 0, 0) : 0;  // falló
            else {
                int lleno = progreso * N_ABAJO;                                         // 0..800
                if (lleno >= (i + 1) * 100) c = led.Color(255, 170, 0);
                else if (lleno > i * 100) c = ((now / 400) % 2) ? led.Color(255, 170, 0) : led.Color(40, 25, 0);
            }
            abajo_pixel(i, c);
        }
        return;
    }
    static const uint32_t FIJOS[10] = {
        0xFF0000, 0xFF5000, 0xFFC000, 0x00FF00, 0x00FFC0, 0x0000FF, 0xA000FF, 0xFF0080, 0xFFB45A, 0xC8DCFF};
    static unsigned long toque_ult = 0;                 // «al tocar»: el brillo baja cada 15 ms
    if (now - toque_ult >= 15) {
        toque_ult = now;
        for (int i = 0; i < 8; i++) toque_v[i] = toque_v[i] > 12 ? toque_v[i] - 12 : 0;
    }
    uint32_t beat_luz = (now - beat_t < 250 && beat) ? (250 - (now - beat_t)) : 0;   // 0..250 al pulso del compás
    for (int i = 0; i < N_ABAJO; i++) {
        uint32_t c = 0;
        uint16_t h_i = (uint16_t)(i * 8192);
        if (aj.led_on && aj.tema < 10) c = FIJOS[aj.tema];
        else if (aj.led_on) switch (aj.tema) {
            case 10: c = led.ColorHSV((uint16_t)(now * 20) + h_i); break;                          // 11 arcoíris
            case 11: c = led.ColorHSV((uint16_t)(now * 3), 255, (uint8_t)((sin(now / 600.0) + 1) * 127)); break;  // 12 respiración
            case 12: {                                                                              // 13 persecución
                int p = (now / 90) % (N_ABAJO * 2);
                int d = abs((p < N_ABAJO ? p : N_ABAJO * 2 - 1 - p) - i);
                c = d == 0 ? led.ColorHSV((uint16_t)(now * 8)) : d == 1 ? led.ColorHSV((uint16_t)(now * 8), 255, 60) : 0;
                break;
            }
            case TEMA_TOCAR: c = led.ColorHSV(toque_h[i], 255, toque_v[i]); break;                  // 14 al tocar
            case 14: {                                                                              // 15 rebote rojo
                int p = (now / 70) % (N_ABAJO * 2 - 2);
                int pos = p < N_ABAJO ? p : N_ABAJO * 2 - 2 - p;
                int d = abs(pos - i);
                c = led.Color(d == 0 ? 255 : d == 1 ? 70 : d == 2 ? 15 : 0, 0, 0);
                break;
            }
            case 15: {                                                                              // 16 destellos
                uint32_t r = (uint32_t)((now / 120) * 2654435761UL + i * 40503UL);
                c = ((r >> 13) % 7 == 0) ? led.Color(255, 255, 255) : led.Color(10, 10, 30);
                break;
            }
            case 16: {                                                                              // 17 fuego
                uint32_t r = (uint32_t)((now / 60) * 2654435761UL + i * 97UL);
                uint8_t v = 140 + (r >> 9) % 116;
                c = led.Color(v, v / 4 + (r >> 17) % 30, 0);
                break;
            }
            case 17: c = led.ColorHSV(30000 + (int)(sin(now / 500.0 + i * 0.7) * 6000), 255, 200); break;   // 18 mar
            case 18: c = (((now / 250) + (i < 4 ? 0 : 1)) % 2) ? led.Color(255, 0, 0) : led.Color(0, 0, 255); break;  // 19 policía
            case 19: c = (((now / 400) + i) % 2) ? led.Color(255, 0, 0) : led.Color(0, 200, 0); break;  // 20 navidad
            case 20: c = led.ColorHSV((uint16_t)(now * 80) + h_i); break;                           // 21 arcoíris rápido
            case 21: c = led.ColorHSV((uint16_t)(now * 10), 255, (uint8_t)((sin(now / 600.0) + 1) * 127)); break;  // 22 todo junto que cambia
            case 22: c = ((i + now / 120) % 3 == 0) ? led.ColorHSV((uint16_t)(now * 10)) : 0; break;  // 23 teatro
            case 23: {                                                                              // 24 cometa
                int p = (now / 60) % (N_ABAJO + 4);
                int d = p - i;
                c = (d >= 0 && d < 4) ? led.ColorHSV((uint16_t)(now * 15), 255, 255 >> (d * 2)) : 0;
                break;
            }
            case 24: c = led.ColorHSV((uint16_t)(beat == 1 ? 0 : 21000), 255, (uint8_t)beat_luz); break;  // 25 al compás
            case 25: c = led.ColorHSV(50000 + (int)(sin(now / 700.0 + i * 0.5) * 8000), 255, 220); break;   // 26 morado y rosa
            case 26: {                                                                              // 27 se llena y se vacía
                int p = (now / 110) % (N_ABAJO * 2);
                bool on = p < N_ABAJO ? i <= p : i > p - N_ABAJO;
                c = on ? led.ColorHSV((uint16_t)(now * 5)) : 0;
                break;
            }
            case 27: {                                                                              // 28 estrellas de colores
                uint32_t r = (uint32_t)((now / 200) * 2654435761UL + i * 7919UL);
                c = ((r >> 11) % 4 == 0) ? led.ColorHSV((uint16_t)(r >> 3)) : 0;
                break;
            }
            case 28: c = led.ColorHSV(1500 + (int)(sin(now / 400.0 + i * 0.9) * 1500), 255, 230); break;   // 29 lava
            case 29: c = led.ColorHSV(26000 + (int)(sin(now / 900.0 + i * 0.6) * 14000), 255, 200); break;  // 30 aurora
            default: c = 0;                                                                         // apagado
        }
        abajo_pixel(i, led.gamma32(c));
    }
}

// v9.4: qué LED hace de Beat i (0..3) y de cada modo, según el giro. Derecho: arriba = metrónomo, lado = modos.
// Girado 90º antihorario: la tira del lado queda arriba (metrónomo, de izquierda a derecha) y la de arriba queda
// a la izquierda (modos, de arriba hacia abajo: AVISO, BATOCERA, MANDO BT, MUSICAL).
int led_beat(int i) { return aj.giro ? LED_TIRA_LADO + i : LED_TIRA_ARRIBA + i; }
int led_modo(int m) { return aj.giro ? LED_TIRA_ARRIBA + 3 - m : LED_TIRA_LADO + m; }

// Tema «al tocar»: la tecla prende los LEDs de abajo que le quedan más cerca. Los 8 van por debajo, alrededor del
// panel (visto de frente). v10.3: el 1 arriba a la izquierda (junto al capacitor), el 2 arriba a la derecha, 3-4
// bajando por la derecha, 5-6 por abajo de derecha a izquierda y 7-8 subiendo por la izquierda.
// Posición en décimas de tecla: x = columna 0..5 (izquierda a derecha), y = fila 0..4 (de abajo hacia arriba).
const int8_t POS_ABAJO[8][2] = {{10, 48}, {40, 48}, {58, 30}, {58, 10}, {40, -8}, {10, -8}, {-8, 10}, {-8, 30}};
void toque(int k) {
    int x = (k % 6) * 10, y = (k / 6) * 10;            // posición física de la tecla
    uint16_t h = (uint16_t)(orden[k] * 2184);          // un color por tecla
    for (int i = 0; i < N_ABAJO; i++) {
        int dx = x - POS_ABAJO[i][0], dy = y - POS_ABAJO[i][1];
        int d2 = dx * dx + dy * dy;                    // distancia al cuadrado (en décimas de tecla)
        uint8_t v = d2 < 500 ? 255 : d2 < 1200 ? 150 : d2 < 2200 ? 60 : 0;
        if (v && v >= toque_v[i]) { toque_v[i] = v; toque_h[i] = h; }
    }
}

// v10.2: color sin el brillo general (NEO_GRB: verde, rojo, azul en el búfer)
void pixel_crudo(int i, uint8_t r, uint8_t g, uint8_t b) {
    uint8_t *p = led.getPixels() + i * 3;
    p[0] = g; p[1] = r; p[2] = b;
}

void pintar_led(unsigned long now) {
    static unsigned long ultimo = 0;
    if (now - ultimo < 40) return;
    ultimo = now;
    uint32_t c;
    bool parpadeo = (now / 250) % 2;
    if (!aj.led_on) c = 0;
    else if (wifi && now < 4000) c = parpadeo ? led.Color(255, 255, 255) : 0;   // Wi-Fi pedido al encender
    else if (grabando) c = parpadeo ? led.Color(255, 0, 0) : led.Color(40, 0, 0);
    else if (espera != F_NADA || espera_pedal != 255) c = led.Color(255, 160, 0);
    else if (config_abajo) c = led.Color(0, 80, 255);
    else if (bloqueo) c = led.Color(120, 0, 160);
    else if (!pico2_viva) c = parpadeo ? led.Color(255, 60, 0) : 0;
    else if (estilos) c = led.Color(0, 160, 160);
    else if (aj.canal == 10) c = led.Color(160, 80, 0);
    else if (aj.dos) c = led.Color(60, 60, 0);
    else c = led.Color(0, 60, 0);
    // v9.3: apagando (rojo que parpadea más rápido al final), reiniciando, destello al cambiar de modo
    if (apagar_t) c = ((now / (apagar_seg >= 7 ? 100 : 250)) % 2) ? led.Color(255, 0, 0) : 0;
    else if (reiniciando) c = parpadeo ? led.Color(160, 0, 255) : 0;
    else if (aviso_t && now - aviso_t < 1500) c = aviso_color;
    if (!aj.led_on) c = 0;
    led.setPixelColor(led_modo(LM_AVISO), c);

    // Beat 1-4: el tiempo actual se enciende y se apaga en 200 ms (el 1 en rojo, los demás en verde)
    unsigned long dt = now - beat_t;
    // v10.3: si el metrónomo no marca (parado, apagado o sin pulsos hace 2 s), la tira muestra el modo en azul
    static const uint8_t PATRON_MODO[6] = {0b0001, 0b0011, 0b0111, 0b0101, 0b1111, 0b1001};
    bool marcando = beat != 0 && dt < 2000;            // v10.7: marca siempre que la RP mande el compás
    for (int i = 0; i < 4; i++) {
        uint32_t b = 0;
        if (aj.led_on && marcando && beat == i + 1 && dt < 200) {
            uint8_t v = (uint8_t)(255 - dt * 255 / 200);
            b = (i == 0) ? led.Color(v, 0, 0) : led.Color(0, v, 0);
        } else if (aj.led_on && !marcando && (PATRON_MODO[modo_rp < 6 ? modo_rp : 0] >> i) & 1) {
            b = led.Color(0, 40, 255);
        }
        led.setPixelColor(led_beat(i), b);
    }
    // Modo: MUSICAL con el color del modo de la RP, MANDO BT azul, BATOCERA morado
    static const uint32_t COLOR_MODO[6] = {0x008C00, 0xFF6400, 0xFF0000, 0xC8B400, 0xFF1E8C, 0x00B4FF};
    led.setPixelColor(led_modo(LM_MUSICAL), (aj.led_on && sistema == SIS_MUSICAL) ? COLOR_MODO[modo_rp < 6 ? modo_rp : 0] : 0);
    led.setPixelColor(led_modo(LM_MANDO), (aj.led_on && sistema == SIS_MANDO) ? led.Color(0, 60, 255) : 0);
    led.setPixelColor(led_modo(LM_BATOCERA), (aj.led_on && sistema == SIS_BATOCERA) ? led.Color(170, 0, 255) : 0);
    // v10.3: señales en las 4 luces de la tira de estado mientras duran (APAGAR y reinicio siguen en AVISO)
    uint32_t sen = 0;
    bool hay = true, rapido = (now / 100) % 2;
    if (config_abajo) sen = rapido ? led.Color(0, 255, 0) : 0;
    else if (grabando) sen = parpadeo ? led.Color(170, 0, 255) : 0;
    else if (espera != F_NADA || espera_pedal != 255) sen = led.Color(255, 120, 0);
    else if (rec_rp == 1) sen = parpadeo ? led.Color(255, 0, 0) : 0;
    else if (rec_rp == 2) sen = led.Color(255, 0, 0);
    else if (rec_rp == 3) sen = led.Color(0, 255, 0);
    else if (rec_rp == 4) sen = parpadeo ? led.Color(255, 120, 0) : 0;      // v10.4: esperando el plato
    else if (rec_rp == 5) sen = led.Color(170, 0, 255);                      // v10.4: Loop en el plato elegido
    else hay = false;
    if (aj.led_on && hay && !apagar_t && !reiniciando)
        for (int m = 0; m < 4; m++) led.setPixelColor(led_modo(m), sen);
    pintar_abajo(now);
    // v10.2: señales de la RP al máximo de brillo (por encima del brillo general y de LED on/off). Se escriben
    // directo en el búfer, que ya guarda los colores con el brillo general (setBrightness) aplicado.
    if (rp_lista && now - rp_lista_t > LISTA_PERDIDA_MS) rp_lista = false;      // la RP se calló
    if (blanco_t && now - blanco_t > BLANCO_MS) blanco_t = 0;
    bool destello = (now / 250) % 2;
    if (blanco_t)
        for (int i = 0; i < N_ABAJO; i++) pixel_crudo(LED_ABAJO + i, destello ? 255 : 0, destello ? 255 : 0, destello ? 255 : 0);
    if (rp_apagada)
        for (int i = 0; i < 4; i++) {
            pixel_crudo(led_beat(i), destello ? 255 : 0, 0, 0);
            pixel_crudo(led_modo(i), destello ? 255 : 0, 0, 0);
        }
    led.show();
}

// ---------------------------------------------------------------- MIDI
void midi3(uint8_t st, uint8_t d1, uint8_t d2) {
    uint8_t m[3] = {st, d1, d2};
    if (sistema != SIS_BATOCERA) usb_midi.write(m, 3);
    esp.write(m, 3);   // v10.1: GP22 = UART a la RP (GPIO15): va TODO, también el canal 16 (APAGAR, volumen)
}

// v9.2: mensajes al ESP (SysEx 7D): 10 = modo y Wi-Fi
void esp_sysex(const uint8_t *d, int n) {
    uint8_t f0 = 0xF0, f7 = 0xF7;
    esp.write(&f0, 1);
    esp.write(d, n);
    esp.write(&f7, 1);
}
void esp_estado() {
    uint8_t d[4] = {0x7D, 0x10, aj.modo, (uint8_t)(wifi ? 1 : 0)};
    esp_sysex(d, 4);
}
void expresion(uint8_t v);
bool expr_pend = false;                      // v10.6: la expresión (CC 11) quedó baja tras el desvanecido del sustain
unsigned long expr_t = 0;
const unsigned long EXPR_VOLVER_MS = 5000;   // si no tocas nada, vuelve a 127 cuando ya no queda cola que se oiga
void nota_on(uint8_t canal, uint8_t nota, uint8_t vel) {
    if (expr_pend) { expr_pend = false; expresion(127); }   // v10.6: justo antes de la nota nueva, no antes
    midi3(0x90 | (canal - 1), nota, vel);
    canales_usados |= (1 << (canal - 1));
}
void nota_off(uint8_t canal, uint8_t nota) { midi3(0x80 | (canal - 1), nota, 0); }
void cc(uint8_t canal, uint8_t num, uint8_t val) { midi3(0xB0 | (canal - 1), num, val); }

void a_rp_cc(uint8_t num, uint8_t val) { cc(CANAL_RP, num, val); }

// v10.7: la expresión (CC 11) del sustain va SOLO a los canales con notas sostenidas (nunca al 10). Antes iba a todos
// los canales usados: el clic del metrónomo (canal 10) y lo demás se callaban unos segundos al soltar el piano.
uint16_t expr_canales = 0;
void expresion(uint8_t v) {
    if (v == ultimo_expr) return;
    ultimo_expr = v;
    for (int c = 0; c < 16; c++) if (expr_canales & (1 << c)) cc(c + 1, 11, v);
    if (v == 127) expr_canales = 0;                    // ya volvieron: la próxima vez solo los que se sostengan
}

// v10.6: al terminar el desvanecido la expresión NO vuelve a 127 enseguida: las notas sueltas siguen con su cola
// (release) y al subir la expresión se oía como un eco medio segundo después. Vuelve con la próxima nota o a los 5 s.
void sus_soltar(bool restaurar) {
    for (int i = 0; i < sus_n; i++) nota_off(sus_canal[i], sus_nota[i]);
    sus_n = 0;
    sus_corriendo = false;
    if (restaurar) { expr_pend = false; expresion(127); }
    else if (ultimo_expr != 127) { expr_pend = true; expr_t = millis(); }
}
void sus_soltar_todo() { sus_soltar(true); }

void panico() {
    sus_n = 0;
    sus_corriendo = false;
    pend_n = 0;
    arp_n = 0;
    if (arp_sonando >= 0) { nota_off(arp_sonando_canal, arp_sonando); arp_sonando = -1; }
    for (int c = 1; c <= 15; c++) { cc(c, 64, 0); cc(c, 123, 0); cc(c, 120, 0); cc(c, 11, 127); }
    for (int c = 1; c <= 15; c++) { uint8_t m[3] = {(uint8_t)(0xB0 | (c - 1)), 123, 0}; esp.write(m, 3); }  // aunque esté en USB
    ultimo_expr = 127;
    for (int i = 0; i < N_KEYS + N_PED; i++) sonando[i].n = 0;
    grabando = false;
    espera = F_NADA;
    espera_pedal = 255;
    pitido(3);
}

// ---------------------------------------------------------------- EEPROM

void ee_escribir(int dir, const void *p, int n) {
    const uint8_t *b = (const uint8_t *)p;
    for (int i = 0; i < n; i++) EEPROM.write(dir + i, b[i]);
}
void ee_leer(int dir, void *p, int n) {
    uint8_t *b = (uint8_t *)p;
    for (int i = 0; i < n; i++) b[i] = EEPROM.read(dir + i);
}
// Corrige valores fuera de rango (EEPROM vieja, respaldo v9.1 o memoria de otra versión)
void validar() {
    if (aj.marca93 != 0x93) { aj.marca93 = 0x93; aj.canal = 10; aj.tema = 0; aj.metro_on = 1; guardar_pronto(); }
    if (aj.marca94 != 0x94) {                          // v9.3 -> v9.4: los temas cambiaron de número
        static const uint8_t de93[9] = {10, 11, 12, 0, 3, 5, 6, 8, TEMA_APAGADO};
        aj.tema = (aj.tema < 9) ? de93[aj.tema] : 10;
        aj.marca94 = 0x94; guardar_pronto();
    }
    if (aj.marca106 != 0xA6) { aj.marca106 = 0xA6; aj.brillo_abajo = 255; aj.abajo_apagado = 0; guardar_pronto(); }
    if (aj.abajo_apagado > 1) aj.abajo_apagado = 0;
    if (aj.canal < 1 || aj.canal > 16) aj.canal = 10;
    if (aj.tema >= N_TEMAS) aj.tema = 10;
    if (aj.metro_on > 1) aj.metro_on = 1;
    if (aj.canal2 < 1 || aj.canal2 > 16) aj.canal2 = (aj.canal % 16) + 1;
    if (aj.escala > 29) aj.escala = 0;
    if (aj.giro > 1) aj.giro = 0;                      // v9.1 tenía 4 giros; ahora solo horizontal o vertical
    if (aj.dos > 1) aj.dos = 0;
    if (aj.modo > MODO_USB) aj.modo = MODO_DAC;
    if (aj.split > 10) aj.split = 0;
    if (aj.layer > 16) aj.layer = 0;
    if (aj.rasgueo > 4) aj.rasgueo = 0;
    if (aj.arp > 5) aj.arp = 0;
    if (aj.sustain > 25) aj.sustain = 0;
    if (aj.fuerza < 1 || aj.fuerza > 127) aj.fuerza = 100;
}

void ee_guardar_todo() {
    uint16_t m = MAGIA;
    ee_escribir(EE_MAGIA, &m, 2);
    ee_escribir(EE_AJUSTES, &aj, sizeof(aj));
    ee_escribir(EE_ACORDES, acordes, sizeof(acordes));
    EEPROM.commit();
    ee_sucio = false;
}
void ee_cargar() {
    uint16_t m = 0;
    ee_leer(EE_MAGIA, &m, 2);
    if (m != MAGIA) {
        aj = Ajustes();
        memset(acordes, 0, sizeof(acordes));
        for (int i = EE_MEMORIAS; i < EE_ACORDES; i++) EEPROM.write(i, 0);
        ee_guardar_todo();
        return;
    }
    ee_leer(EE_AJUSTES, &aj, sizeof(aj));
    ee_leer(EE_ACORDES, acordes, sizeof(acordes));
    validar();
    for (int c = 0; c < 16; c++)
        for (int d = 0; d < N_DEST; d++) if (acordes[c][d].n > MAX_NOTAS) acordes[c][d].n = 0;
}

// Memorias (Config + Guardar / Cargar, luego tecla 1 a 16): todo menos los acordes.
void memoria_guardar(int m) {
    uint8_t marca = 0xA5;
    ee_escribir(EE_MEMORIAS + m * MEM_TAM, &marca, 1);
    ee_escribir(EE_MEMORIAS + m * MEM_TAM + 1, &aj, sizeof(aj));
    EEPROM.commit();
    pitido(2);
}
bool memoria_cargar(int m) {
    if (EEPROM.read(EE_MEMORIAS + m * MEM_TAM) != 0xA5) { pitido(4); return false; }
    uint8_t led_on = aj.led_on, zumb_on = aj.zumb_on, modo = aj.modo, tema = aj.tema, metro = aj.metro_on;
    uint8_t brillo = aj.brillo_abajo, ab_off = aj.abajo_apagado;
    ee_leer(EE_MEMORIAS + m * MEM_TAM + 1, &aj, sizeof(aj));
    aj.brillo_abajo = brillo;                          // v10.6: el brillo y el apagado de abajo tampoco viajan
    aj.abajo_apagado = ab_off;
    aj.marca106 = 0xA6;
    aj.led_on = led_on;
    aj.zumb_on = zumb_on;
    aj.modo = modo;                                    // el modo DAC/BLE/USB no viaja en las memorias
    aj.tema = tema;                                    // v9.3: tampoco el tema de LEDs ni el metrónomo
    aj.metro_on = metro;
    aj.marca93 = 0x93;
    aj.marca94 = 0x94;
    validar();
    guardar_pronto();
    pitido(1);
    return true;
}

// ---------------------------------------------------------------- orden de las notas según el giro
void calcular_orden() {
    // Coordenadas que ve el músico con el panel girado: x a la derecha, y hacia arriba.
    // v9.2: solo dos posiciones. Horizontal = 6 columnas x 5 filas; vertical = 5 columnas x 6 filas.
    int ancho = aj.giro ? 5 : 6, alto = aj.giro ? 6 : 5;
    for (int k = 0; k < N_KEYS; k++) {
        int c = k % 6, r = k / 6, x, y;
        if (aj.giro) { x = 4 - r; y = c; }             // v9.4: 90º antihorario (la columna 1 queda abajo)
        else { x = c; y = r; }
        orden[k] = y * ancho + x;
        mitad_de[k] = (c < 3) ? 0 : 1;                 // el corte del split es físico: 3 + 3 columnas
        // 2 jugadores: el 1 tiene las 3 filas de abajo (18 en horizontal, 15 en vertical); el 2 las de arriba,
        // sentado de frente: su primera nota queda abajo a la izquierda vista desde su lado.
        if (y < 3) { jugador_de[k] = 0; orden_jug[k] = y * ancho + x; }
        else { jugador_de[k] = 1; orden_jug[k] = (alto - 1 - y) * ancho + (ancho - 1 - x); }
    }
    for (int k = 0; k < N_KEYS; k++) {                 // número dentro de su mitad, en el mismo orden de lectura
        int n = 0;
        for (int j = 0; j < N_KEYS; j++)
            if (mitad_de[j] == mitad_de[k] && orden[j] < orden[k]) n++;
        orden_mitad[k] = n;
    }
}

// Número que ve el músico (1 = abajo a la izquierda) de una tecla física, para elegir opciones
int numero_tecla(int k) { return orden[k] + 1; }
// En 2 jugadores, el número dentro del área de su jugador
int numero_jug(int k) { return orden_jug[k] + 1; }

// ---------------------------------------------------------------- de tecla a nota
int nota_escala(int indice, int base) {
    const Escala &e = ESCALAS[aj.escala];
    int n = base + 12 * (indice / e.n) + e.g[indice % e.n];
    while (n > 127) n -= 72;                           // fuera de rango: vuelve a empezar cerca del centro
    while (n < 0) n += 72;
    return n;
}

// Qué canal y qué nota da una tecla física (sin acordes). Devuelve false si no suena.
bool tecla_a_nota(int k, uint8_t &canal, uint8_t &nota) {
    int lado = mitad_de[k];
    int ci, cd;                                        // canal de cada mitad
    if (multi) {                                       // v10.4: Multipistas: un solo canal, sin split ni 2 jugadores
        canal = aj.canal;
        if (canal == 10) { nota = BATERIA_18[orden[k] % MULTI_TECLAS]; return true; }
        nota = nota_escala(orden[k], 60 + 12 * aj.oct[0] + aj.tr[0]);
        return true;
    }
    if (aj.dos) {                                      // v9.2: cada jugador su canal, octava y transposición
        int j = jugador_de[k];
        canal = j ? aj.canal2 : aj.canal;
        if (canal == 10) { nota = BATERIA_30[orden_jug[k]]; return true; }
        nota = nota_escala(orden_jug[k], 60 + 12 * aj.oct[j] + aj.tr[j]);
        return true;
    }
    if (aj.split == 0) {
        canal = aj.canal;
        if (canal == 10) { nota = BATERIA_30[orden[k]]; return true; }
        nota = nota_escala(orden[k], 60 + 12 * aj.oct[0] + aj.tr[0]);
        return true;
    }
    if (aj.split <= 8) {
        if (aj.split == 5) { ci = 9; cd = 1; }
        else { ci = aj.split * 2 - 1; cd = aj.split * 2; }
    } else if (aj.split == 9) { ci = 10; cd = aj.split_canal; }
    else { ci = aj.split_canal; cd = 10; }
    canal = lado ? cd : ci;
    if (canal == 10) { nota = BATERIA_15[orden_mitad[k]]; return true; }
    int base = (lado ? 60 : 48) + 12 * aj.oct[lado] + aj.tr[lado];
    nota = nota_escala(orden_mitad[k], base);
    return true;
}

uint8_t velocidad() {
    int v = aj.fuerza;
    if (aj.humanizar) v += random(-12, 13);
    return (uint8_t)constrain(v, 1, 127);
}

const uint8_t RASGUEO_MS[5] = {0, 10, 20, 40, 80};

void sonar(int dest, uint8_t canal, uint8_t nota, uint8_t vel, int orden_en_acorde) {
    Sonando &s = sonando[dest];
    if (s.n < MAX_NOTAS * 2) { s.nota[s.n] = nota; s.canal[s.n] = canal; s.n++; }
    if (aj.arp) {                                       // el arpegiador las toca a tempo
        if (arp_n < 24) { arp_nota[arp_n] = nota; arp_canal[arp_n] = canal; arp_n++; }
        return;
    }
    unsigned long espera_ms = (unsigned long)RASGUEO_MS[aj.rasgueo] * orden_en_acorde;
    if (espera_ms == 0 || pend_n >= MAX_PEND) nota_on(canal, nota, vel);
    else pend[pend_n++] = {millis() + espera_ms, nota, canal, vel};
}

void quitar_arp(uint8_t nota, uint8_t canal) {
    for (int i = 0; i < arp_n; i++)
        if (arp_nota[i] == nota && arp_canal[i] == canal) {
            for (int j = i; j < arp_n - 1; j++) { arp_nota[j] = arp_nota[j + 1]; arp_canal[j] = arp_canal[j + 1]; }
            arp_n--;
            return;
        }
}

int teclas_apretadas() {
    int n = 0;
    for (int i = 0; i < N_KEYS + N_PED; i++) if (sonando[i].n) n++;
    return n;
}

void callar(int dest) {
    Sonando &s = sonando[dest];
    for (int i = 0; i < s.n; i++) {
        for (int p = 0; p < pend_n; p++)                // si todavía no sonaba por el rasgueo, se cancela
            if (pend[p].nota == s.nota[i] && pend[p].canal == s.canal[i]) { pend[p] = pend[--pend_n]; break; }
        if (aj.arp) { quitar_arp(s.nota[i], s.canal[i]); continue; }
        bool con_sustain = (aj.sustain > 0 || pedal_sustain) && s.canal[i] != 10;
        if (con_sustain && sus_n < MAX_SUS) {
            sus_nota[sus_n] = s.nota[i]; sus_canal[sus_n] = s.canal[i]; sus_n++;
            expr_canales |= (1 << (s.canal[i] - 1));    // v10.7: solo este canal baja con el desvanecido
        }
        else nota_off(s.canal[i], s.nota[i]);
    }
    s.n = 0;
    if (sus_n && teclas_apretadas() == 0 && !pedal_sustain && aj.sustain) {   // el desvanecido cuenta desde la última
        sus_inicio = millis();
        sus_corriendo = true;
    }
}

// Toca una tecla (o pedal) como nota o como acorde
void tocar(int dest) {
    if (sus_n && (sus_corriendo || !pedal_sustain)) sus_soltar_todo();   // tocar de nuevo corta lo sostenido
    uint8_t canal, nota;
    int k = dest < N_KEYS ? dest : -1;
    if (k >= 0 && !tecla_a_nota(k, canal, nota)) return;
    if (k < 0) canal = aj.canal;
    uint8_t vel = velocidad();
    Acorde &a = acordes[canal - 1][dest];
    if (aj.acorde && a.n) {
        for (int i = 0; i < a.n; i++) sonar(dest, canal, a.notas[i], velocidad(), i);
    } else if (k >= 0) {
        sonar(dest, canal, nota, vel, 0);
    } else return;
    if (aj.layer && aj.layer != canal) {
        if (aj.acorde && a.n) for (int i = 0; i < a.n; i++) sonar(dest, aj.layer, a.notas[i], vel, i);
        else if (k >= 0) sonar(dest, aj.layer, nota, vel, 0);
    }
}

// Canal en el que suena una tecla o pedal (los pedales usan el canal del jugador 1)
uint8_t canal_de(int dest) {
    uint8_t canal = aj.canal, nota;
    if (dest < N_KEYS) tecla_a_nota(dest, canal, nota);
    return canal;
}

// ---------------------------------------------------------------- grabar acordes
void grabar_tecla(int dest) {
    // Primer toque = destino. Luego hasta 4 notas. Se guarda al llegar a 4 o al tocar otra vez el destino.
    if (graba_dest < 0) {
        graba_dest = dest;
        graba.n = 0;
        pitido(1);
        return;
    }
    uint8_t canal = canal_de(graba_dest), nota;     // v9.2: el canal de la tecla destino (split / 2 jugadores)
    uint8_t canal_dest = canal;
    if (dest == graba_dest) {
        if (graba.n == 0) {                            // destino dos veces sin notas = borrar ese acorde
            acordes[canal - 1][dest].n = 0;
            pitido(3);
        } else {
            acordes[canal - 1][dest] = graba;
            pitido(2);
        }
        graba_dest = -1;
        guardar_pronto();
        return;
    }
    if (dest >= N_KEYS) return;                        // los pedales no son notas
    if (!tecla_a_nota(dest, canal, nota)) return;
    canal = canal_dest;                                // se graba y se oye en el canal del destino
    nota_on(canal, nota, velocidad());                 // se oye lo que grabas
    nota_off(canal, nota);
    if (graba.n < MAX_NOTAS) graba.notas[graba.n++] = nota;
    if (graba.n == MAX_NOTAS) {
        acordes[canal_dest - 1][graba_dest] = graba;
        graba_dest = -1;
        pitido(2);
        guardar_pronto();
    }
}

// ---------------------------------------------------------------- funciones
void cambiar_oct(int lado, int d) {
    if (aj.split == 0 && !aj.dos) { aj.oct[0] = aj.oct[1] = constrain(aj.oct[0] + d, -4, 4); }
    else aj.oct[lado] = constrain(aj.oct[lado] + d, -4, 4);
    pitido(1);
}
void cambiar_tr(int lado, int d) {
    if (aj.split == 0 && !aj.dos) { aj.tr[0] = aj.tr[1] = constrain(aj.tr[0] + d, -12, 12); }
    else aj.tr[lado] = constrain(aj.tr[lado] + d, -12, 12);
    pitido(1);
}

void callar_todo() { for (int i = 0; i < N_KEYS + N_PED; i++) if (sonando[i].n) callar(i); }

// v9.2: GIRAR = horizontal <-> vertical
void girar() {
    callar_todo();
    aj.giro = !aj.giro;
    calcular_orden();
    pitido(aj.giro + 1);
    guardar_pronto();
}
// v9.2: Config + GIRAR = 2 jugadores on/off
void dos_jugadores() {
    callar_todo();
    aj.dos = !aj.dos;
    if (aj.dos) aj.split = 0;                          // el split no se usa con 2 jugadores
    if (aj.canal2 == aj.canal) aj.canal2 = (aj.canal % 16) + 1;
    calcular_orden();
    pitido(aj.dos ? 2 : 1);
    guardar_pronto();
}
// v9.2: DAC -> BLE -> solo USB, sin reiniciar
void cambiar_modo_a(uint8_t m) {
    panico();                                          // todas las notas fuera antes de cambiar
    aj.modo = m % 3;
    esp_estado();
    beep_rep = 0;
    pitido(aj.modo + 1);                               // 1 = DAC, 2 = BLE, 3 = solo USB
    guardar_pronto();
}
void cambiar_modo() { cambiar_modo_a(aj.modo + 1); }

void funcion(uint8_t f) {
    if (bloqueo && f != F_BLOQUEO) { pitido(4); return; }
    switch (f) {
        case F_OCT_I_M: cambiar_oct(0, -1); break;
        case F_OCT_I_P: cambiar_oct(0, +1); break;
        case F_OCT_D_M: cambiar_oct(1, -1); break;
        case F_OCT_D_P: cambiar_oct(1, +1); break;
        case F_TR_I_M: cambiar_tr(0, -1); break;
        case F_TR_I_P: cambiar_tr(0, +1); break;
        case F_TR_D_M: cambiar_tr(1, -1); break;
        case F_TR_D_P: cambiar_tr(1, +1); break;
        case F_VOL_M: a_rp_cc(102, 63); break;
        case F_VOL_P: a_rp_cc(102, 65); break;
        case F_SUS_M: if (aj.sustain) aj.sustain--; pitido(aj.sustain ? 1 : 2); break;
        case F_SUS_P: if (aj.sustain < 25) aj.sustain++; pitido(aj.sustain == 25 ? 3 : 1); break;
        case F_ACORDE: aj.acorde = !aj.acorde; pitido(aj.acorde ? 1 : 2); break;
        case F_GRABAR: grabando = !grabando; graba_dest = -1; pitido(grabando ? 1 : 2); break;
        case F_GIRAR: girar(); return;
        case F_MODO: a_rp_cc(105, 127); pitido(1); break;   // v10.3: siguiente modo de la RP
        case F_LED: aj.led_on = !aj.led_on; break;
        case F_ZUMB: aj.zumb_on = !aj.zumb_on; if (aj.zumb_on) pitido(1); break;
        case F_FUERZA_M: aj.fuerza = max(10, aj.fuerza - 15); pitido(1); break;
        case F_FUERZA_P: aj.fuerza = min(127, aj.fuerza + 15); pitido(aj.fuerza == 127 ? 3 : 1); break;
        case F_HUMANIZAR: aj.humanizar = !aj.humanizar; pitido(aj.humanizar ? 1 : 2); break;
        case F_BLOQUEO: bloqueo = !bloqueo; pitido(bloqueo ? 3 : 1); break;
        case F_CANAL: case F_ESCALA: case F_SPLIT: case F_GUARDAR: case F_CARGAR:
        case F_RASGUEO: case F_ARP: case F_LAYER:
            espera = f; espera_t = millis(); pitido(1); return;   // la siguiente tecla elige
        default: pitido(4); return;
    }
    guardar_pronto();
}

// Segunda parte de las funciones de dos tiempos: n = número de la tecla (1 = abajo a la izquierda)
bool jugador_elige = false;                            // v9.2: la tecla elegida es del jugador 2
void elegir(uint8_t f, int n) {
    switch (f) {
        case F_CANAL:
            if (n > 16) { pitido(4); return; }
            callar_todo();
            if (aj.dos && jugador_elige) aj.canal2 = n;   // 2 jugadores: el canal es del jugador de esa tecla
            else aj.canal = n;
            if (multi) a_rp_cc(106, aj.canal - 1);      // v10.4: la RP graba el plato con este canal
            break;
        case F_ESCALA: aj.escala = n - 1; break;
        case F_SPLIT:
            if (n > 10 || aj.dos) { pitido(4); return; }
            if (aj.split == n) aj.split = 0;            // la misma tecla otra vez quita el split
            else {
                aj.split = n;
                if (n >= 9) aj.split_canal = (aj.canal == 10) ? 1 : aj.canal;
            }
            break;
        case F_GUARDAR: if (n > N_MEM) { pitido(4); return; } memoria_guardar(n - 1); espera = F_NADA; return;
        case F_CARGAR: if (n > N_MEM) { pitido(4); return; } memoria_cargar(n - 1); calcular_orden(); espera = F_NADA; return;
        case F_RASGUEO: if (n > 5) { pitido(4); return; } aj.rasgueo = n - 1; break;
        case F_ARP:
            if (n > 6) { pitido(4); return; }
            aj.arp = n - 1;
            arp_n = 0;
            if (arp_sonando >= 0) { nota_off(arp_sonando_canal, arp_sonando); arp_sonando = -1; }
            break;
        case F_LAYER: if (n > 16) { pitido(4); return; } aj.layer = (aj.layer == n) ? 0 : n; break;
    }
    espera = F_NADA;
    pitido(2);
    guardar_pronto();
}

// ---------------------------------------------------------------- arpegiador
const float ARP_DIV[6] = {0, 1.0, 0.5, 0.25, 1.0 / 3, 1.0 / 6};   // fracción de negra
void atender_arp(unsigned long now) {
    if (!aj.arp || arp_n == 0) {
        if (arp_sonando >= 0) { nota_off(arp_sonando_canal, arp_sonando); arp_sonando = -1; }
        return;
    }
    unsigned long paso = (unsigned long)(60000.0 / tempo * ARP_DIV[aj.arp]);
    if (now - arp_t < paso) return;
    arp_t = now;
    if (arp_sonando >= 0) nota_off(arp_sonando_canal, arp_sonando);
    // sube por las notas apretadas de grave a agudo
    int idx[24];
    for (int i = 0; i < arp_n; i++) idx[i] = i;
    for (int i = 1; i < arp_n; i++)
        for (int j = i; j > 0 && arp_nota[idx[j]] < arp_nota[idx[j - 1]]; j--) { int t = idx[j]; idx[j] = idx[j - 1]; idx[j - 1] = t; }
    arp_pos = (arp_pos + 1) % arp_n;
    int e = idx[arp_pos];
    arp_sonando = arp_nota[e];
    arp_sonando_canal = arp_canal[e];
    nota_on(arp_sonando_canal, arp_sonando, velocidad());
}

// ---------------------------------------------------------------- teclas
// v10.4: en Multipistas, ¿esta tecla manda su número a la RP (plato u orden) en vez de sonar?
bool multi_orden(int dest) {
    if (!multi || dest >= N_KEYS) return false;
    return multi == 1 || orden[dest] >= MULTI_TECLAS;
}

void tecla_abajo(int dest) {
    bool es_pedal = dest >= N_KEYS;
    if (config_abajo) {
        config_uso = true;
        if (es_pedal) { espera_pedal = dest - N_KEYS; pitido(1); return; }     // Config + pedal + tecla de función
        if (espera_pedal != 255) {
            aj.pedal_fun[espera_pedal] = FUN_TECLA[dest];
            espera_pedal = 255;
            pitido(2);
            guardar_pronto();
            return;
        }
        if (FUN_TECLA[dest] == F_GRABAR) { grabar_abajo_t = millis(); grabar_borrado = false; }
        funcion(FUN_TECLA[dest]);
        return;
    }
    if (espera != F_NADA) {
        if (es_pedal) return;
        jugador_elige = aj.dos && jugador_de[dest] == 1;
        elegir(espera, (aj.dos && espera == F_CANAL) ? numero_jug(dest) : numero_tecla(dest));
        return;
    }
    if (grabando) { grabar_tecla(dest); return; }
    if (es_pedal) {
        uint8_t f = aj.pedal_fun[dest - N_KEYS];
        if (acordes[aj.canal - 1][dest].n) { tocar(dest); return; }        // un pedal con acorde lo toca
        if (f == F_PEDAL_SUSTAIN) { pedal_sustain = true; return; }
        if (f != F_NADA) funcion(f);
        return;
    }
    if (estilos || multi_orden(dest)) {                  // Estilos / Multipistas de la RP: la tecla no suena
        midi3(0x90 | (CANAL_RP - 1), orden[dest], 100);
        return;
    }
    tocar(dest);
}

void tecla_arriba(int dest) {
    if (dest >= N_KEYS && aj.pedal_fun[dest - N_KEYS] == F_PEDAL_SUSTAIN && !acordes[aj.canal - 1][dest].n) {
        pedal_sustain = false;
        if (sus_n && teclas_apretadas() == 0) {
            if (aj.sustain) { sus_inicio = millis(); sus_corriendo = true; }
            else sus_soltar_todo();
        }
        return;
    }
    if ((estilos || multi_orden(dest)) && dest < N_KEYS) { midi3(0x80 | (CANAL_RP - 1), orden[dest], 0); return; }
    if (sonando[dest].n) callar(dest);
}

// v9.3: teclas como mandos. Jugador 1 = columnas 1-3, jugador 2 = columnas 4-6; botón = número dentro de su mitad.
void mando_tecla(int k, bool abajo) {
    int j = mitad_de[k], b = orden_mitad[k];
    if (sistema == SIS_BATOCERA) {
        uint32_t bit = 1UL << b;
        botones[j] = abajo ? (botones[j] | bit) : (botones[j] & ~bit);
        mando_sucio[j] = true;
    } else {                                           // mando Bluetooth: la RP recibe nota j*16 + b en el canal 16
        uint8_t m[3] = {(uint8_t)((abajo ? 0x90 : 0x80) | (CANAL_RP - 1)), (uint8_t)(j * 16 + b), (uint8_t)(abajo ? 127 : 0)};
        usb_midi.write(m, 3);
    }
}
void enviar_mandos() {
    if (sistema != SIS_BATOCERA) return;
    for (int j = 0; j < 2; j++) {
        if (!mando_sucio[j] || !mando_usb[j].ready()) continue;
        hid_gamepad_report_t r = {};
        r.hat = GAMEPAD_HAT_CENTERED;
        r.buttons = botones[j];
        if (mando_usb[j].sendReport(0, &r, sizeof(r))) mando_sucio[j] = false;
    }
}

void cambio_tecla(int dest, bool abajo) {
    if (tecla[dest] == abajo) return;
    tecla[dest] = abajo;
    if (dest < N_KEYS) {                               // v9.4: TEMA + tecla = elegir el tema de los LEDs de abajo
        if (abajo && extra[0]) {
            aj.tema = numero_tecla(dest) - 1;
            tema_uso = true; tecla_ignorar[dest] = true;
            if (progreso >= 120) progreso = -1;
            pitido(1); guardar_pronto();
            return;
        }
        if (tecla_ignorar[dest]) { if (!abajo) tecla_ignorar[dest] = false; return; }
        if (abajo) toque(dest);
    }
    if (sistema != SIS_MUSICAL) {                      // v9.3: mando USB o Bluetooth (los pedales no cuentan)
        if (dest < N_KEYS) mando_tecla(dest, abajo);
        return;
    }
    if (abajo) tecla_abajo(dest);
    else tecla_arriba(dest);
}

// ---------------------------------------------------------------- MIDI que llega (USB de la RP/PC y del ESP32)
// v9.2: cada origen tiene su propio lector, así un SysEx del ESP no se mezcla con lo que llega por USB.
struct Lector {
    uint8_t st = 0, d[2];
    int n = 0;
    bool sysex = false;
    uint8_t sx[8200];
    int sx_n = 0;
};
Lector rx_usb, rx_esp;

// F0 7D 02 <EEPROM en nibbles> F7 (mismo formato que la v9.1: los respaldos viejos sirven)
void mandar_respaldo(Stream &dst) {
    uint8_t cab[3] = {0xF0, 0x7D, 0x02};
    dst.write(cab, 3);
    for (int i = 0; i < EE_FIN; i++) {
        uint8_t b = EEPROM.read(i);
        uint8_t m[2] = {(uint8_t)(b >> 4), (uint8_t)(b & 15)};
        while (dst.write(m, 2) == 0) delay(1);
        if ((i & 31) == 31) delay(1);
    }
    uint8_t fin = 0xF7;
    dst.write(&fin, 1);
}

void recibir_respaldo(Lector &L) {
    // sx = 7D 03 <nibbles>
    int n = (L.sx_n - 2) / 2;
    if (n < EE_FIN) { pitido(4); return; }
    callar_todo();
    uint8_t modo = aj.modo;
    for (int i = 0; i < EE_FIN; i++) EEPROM.write(i, (uint8_t)(((L.sx[2 + 2 * i] & 15) << 4) | (L.sx[3 + 2 * i] & 15)));
    EEPROM.commit();
    ee_cargar();
    aj.modo = modo;                                    // restaurar no cambia el modo DAC/BLE/USB
    calcular_orden();
    pitido(2);
}

// v9.2: el ESP pide los ajustes para mostrarlos en su web: F0 7D 05 <10 valores> F7
const int N_AJ_WEB = 10;
uint8_t *ajuste_web(int i) {
    switch (i) {
        case 0: return &aj.canal;   case 1: return &aj.escala; case 2: return &aj.giro;
        case 3: return &aj.dos;     case 4: return &aj.canal2; case 5: return &aj.modo;
        case 6: return &aj.split;   case 7: return &aj.layer;  case 8: return &aj.fuerza;
        case 9: return &aj.sustain;
    }
    return nullptr;
}
void mandar_ajustes() {
    uint8_t d[2 + N_AJ_WEB] = {0x7D, 0x05};
    for (int i = 0; i < N_AJ_WEB; i++) d[2 + i] = *ajuste_web(i) & 0x7F;
    esp_sysex(d, sizeof(d));
}
// F0 7D 06 <número> <valor> F7: cambia un ajuste desde la web del ESP
void cambiar_ajuste(int i, uint8_t v) {
    uint8_t *p = ajuste_web(i);
    if (!p) return;
    callar_todo();
    uint8_t modo = aj.modo;
    *p = v;
    validar();
    if (aj.dos) aj.split = 0;
    calcular_orden();
    if (aj.modo != modo) { aj.modo = modo; cambiar_modo_a(v); }
    guardar_pronto();
    pitido(1);
    mandar_ajustes();
}

void fin_sysex(Lector &L, bool de_esp) {
    if (L.sx_n < 2 || L.sx[0] != 0x7D) return;
    uint8_t t = L.sx[1];
    if (t == 0x01) { if (de_esp) mandar_respaldo(esp); else mandar_respaldo(usb_midi); }
    else if (t == 0x03) recibir_respaldo(L);
    else if (de_esp && t == 0x04) mandar_ajustes();
    else if (de_esp && t == 0x06 && L.sx_n >= 4) cambiar_ajuste(L.sx[2], L.sx[3]);
    else if (de_esp && t == 0x20 && L.sx_n >= 3) ble_conectado = L.sx[2] & 1;
}

// Reloj MIDI (24 pulsos por negra) para los 4 LEDs del metrónomo: sirve con la RP, una PC o un celular por BLE
void reloj(uint8_t b) {
    unsigned long now = millis();
    if (b == 0xFA) { reloj_pulsos = 0; beat = 0; }
    else if (b == 0xFB) { if (reloj_pulsos < 0) reloj_pulsos = 0; }
    else if (b == 0xFC) { reloj_pulsos = -1; beat = 0; }
    else if (b == 0xF8 && reloj_pulsos >= 0) {
        if (reloj_pulsos % 24 == 0) { beat = beat % 4 + 1; beat_t = now; }
        reloj_pulsos = (reloj_pulsos + 1) % 96;
    }
}

void midi_entrante(Lector &L, uint8_t b, bool de_esp) {
    if (b >= 0xF8) { reloj(b); return; }                // tiempo real: puede llegar en medio de otro mensaje
    if (de_esp) esp_t = millis();
    if (b == 0xF0) { L.sysex = true; L.sx_n = 0; return; }
    if (L.sysex) {
        if (b == 0xF7) { L.sysex = false; fin_sysex(L, de_esp); return; }
        if (b & 0x80) { L.sysex = false; }
        else { if (L.sx_n < (int)sizeof(L.sx)) L.sx[L.sx_n++] = b; return; }
    }
    if (b & 0x80) { L.st = b; L.n = 0; return; }
    if (!L.st) return;
    L.d[L.n++] = b;
    uint8_t tipo = L.st & 0xF0;
    int largo = (tipo == 0xC0 || tipo == 0xD0) ? 1 : 2;
    if (L.n < largo) return;
    L.n = 0;
    if (tipo == 0xB0 && (L.st & 0x0F) == CANAL_RP - 1) {
        static uint8_t msb = 12;
        if (L.d[0] == 110) {
            bool nuevo = L.d[1] >= 64;
            if (nuevo != estilos) callar_todo();
            estilos = nuevo;
        } else if (L.d[0] == 120) {                     // v10.4: Multipistas: 0 normal, 1 platos, 2 teclas
            uint8_t nuevo = L.d[1] <= 2 ? L.d[1] : 0;
            if (nuevo != multi) {
                callar_todo();
                if (!multi) a_rp_cc(106, aj.canal - 1);  // al entrar: la RP sabe con qué canal se graba
            }
            multi = nuevo;
        } else if (L.d[0] == 122) {                     // v10.6: brillo de los 8 LEDs de abajo (web de la RP)
            uint8_t b = (uint8_t)(L.d[1] >= 127 ? 255 : L.d[1] * 2);
            if (b != aj.brillo_abajo) { aj.brillo_abajo = b; guardar_pronto(); }
        } else if (L.d[0] == 121) {                     // v10.4: zumbador por orden de la RP
            if (L.d[1] == 10) pitido_largo();
            else if (L.d[1] >= 1 && L.d[1] <= 9) pitido(L.d[1]);
        } else if (L.d[0] == 111) msb = L.d[1];
        else if (L.d[0] == 112) {
            float t = ((msb << 7) | L.d[1]) / 10.0;
            if (t >= 20 && t <= 400) tempo = t;
        } else if (L.d[0] == 118 && L.d[1] >= 64) {     // v10.2: la RP está lista para sonar (cada 2 s)
            unsigned long t = millis();
            if (!rp_lista) blanco_t = t ? t : 1;        // empezó a llegar: parpadeo blanco abajo
            rp_lista = true;
            rp_lista_t = t;
            rp_apagada = false;
        } else if (L.d[0] == 119 && L.d[1] >= 64) {     // v10.2: la RP terminó de apagarse
            rp_apagada = true;
            rp_lista = false;
            blanco_t = 0;
        } else if (L.d[0] == 116) {                     // v9.4: modo de la RP (color del LED MUSICAL)
            modo_rp = L.d[1] < 6 ? L.d[1] : 0;          // v10.3: 5 = Caja de ritmos
        } else if (L.d[0] == 117) {                     // v10.3: grabación en la RP: 0 nada, 1 lista, 2 grabando, 3 suena
            rec_rp = L.d[1] <= 5 ? L.d[1] : 0;          // v10.4: 4 espera el plato, 5 Loop
        } else if (L.d[0] == 115) {                     // v9.3: progreso de la instalación (0-100, 120 bien, 121 falló, 127 nada)
            progreso = (L.d[1] == 127) ? -1 : L.d[1];
            progreso_t = millis();
        } else if (L.d[0] == 114) {                     // v9.2: tiempo del compás 1-4 (0 = parar) para los LEDs
            beat = (L.d[1] <= 4) ? L.d[1] : 0;
            beat_t = millis();
        }
    }
}

// ---------------------------------------------------------------- Config y pedales (con antirrebote)
struct Boton { int pin; bool crudo, estable; unsigned long t; };
Boton b_pedal[N_PED] = {{-1, false, false, 0}, {-1, false, false, 0}, {-1, false, false, 0}};   // v10.1: sin pedales

bool leer_boton(Boton &b, unsigned long now, bool &cambio) {
    bool v = !digitalRead(b.pin);
    cambio = false;
    if (v != b.crudo) { b.crudo = v; b.t = now; }
    if (now - b.t > 20 && b.crudo != b.estable) { b.estable = b.crudo; cambio = true; }
    return b.estable;
}

Boton b_girar = {PIN_GIRAR, false, false, 0};

// v9.3: CONFIG está en la barra de la Pico 2 (llega por el enlace ya sin rebotes)
bool config_estado = false, config_cambio = false;
void atender_config(unsigned long now) {
    bool cambio = config_cambio, abajo = config_estado;
    config_cambio = false;
    if (config_ignorar) {                              // el toque de encender (Wi-Fi del ESP) no cuenta
        if (!abajo) config_ignorar = false;
        return;
    }
    if (cambio && abajo) {
        config_abajo = true;
        config_uso = false;
        config_t = now;
    } else if (cambio && !abajo) {
        config_abajo = false;
        espera_pedal = 255;
        if (!config_uso && now - config_t < 400) {      // toque corto de Config
            if (now - config_ultimo_toque < 350) { panico(); config_ultimo_toque = 0; }
            else {
                config_ultimo_toque = now;
                if (espera != F_NADA) { espera = F_NADA; pitido(2); }   // un toque cancela una espera
            }
        }
    }
    // Config + Grabar mantenidas 5 s: borra los acordes del canal
    if (config_abajo && tecla[20] && grabar_abajo_t && !grabar_borrado && now - grabar_abajo_t > 5000) {
        for (int d = 0; d < N_DEST; d++) acordes[aj.canal - 1][d].n = 0;
        grabar_borrado = true;
        grabando = false;
        pitido_largo();
        guardar_pronto();
    }
    if (!tecla[20]) grabar_abajo_t = 0;
}

// ---------------------------------------------------------------- v9.3: modos, apagado y la barra de 5 botones
void a_pico2(uint8_t cmd, uint8_t v) { uint8_t m[2] = {cmd, v}; enlace.write(m, 2); }
// En Batocera, las órdenes van como botones 30 y 31 del mando 1; las lee rp-ordenes.py dentro de Batocera.
const int BOTON_APAGAR = 29, BOTON_REINICIAR = 30;   // bits (botón 30 y 31 de Linux: BTN_TRIGGER_HAPPY14 y 15)
unsigned long orden_t = 0;
void orden_batocera(int bit) { botones[0] |= (1UL << bit); mando_sucio[0] = true; orden_t = millis(); }
void avisar(uint32_t color, int veces) { aviso_t = millis(); aviso_color = color; beep_rep = 0; pitido(veces); }

void avisar_modo_rp() { if (sistema != SIS_BATOCERA) a_rp_cc(104, sistema == SIS_MANDO ? 1 : 0); }

void cambiar_sistema(uint8_t nuevo) {
    callar_todo();
    panico();
    botones[0] = botones[1] = 0;
    sistema = nuevo;
    avisar_modo_rp();
    if (sistema == SIS_MANDO) avisar(led.Color(0, 60, 255), 2);
    else avisar(led.Color(0, 160, 0), 1);
}

void extra_cambio(int i, bool abajo) {
    unsigned long now = millis();
    if (i != 2) atender_config(now);                   // v10.7: primero se aplica un CONFIG que llegó en esta vuelta
    extra[i] = abajo;
    if (i == 2) {                                      // CONFIG
        if (abajo && now - arranque_t < 1500 && sistema == SIS_MUSICAL) {   // apretado al encender: Wi-Fi del ESP
            wifi = true; config_ignorar = true; pitido(3); esp_estado();
        }
        config_estado = abajo; config_cambio = true;
        return;
    }
    if (i == 4) {                                      // APAGAR: mantener 10 s (o un toque si la RP está apagada)
        if (abajo) {
            apagar_t = now; apagar_seg = 0; apagado_pedido = false; pitido(1);
        } else {
            if (apagar_t && !apagado_pedido) { beep_rep = 0; pitido(2); }   // soltó antes: cancelado
            apagar_t = 0;
        }
        return;
    }
    if (i == 0) {                                      // v9.4: TEMA solo (al soltarlo) = siguiente tema
        if (abajo) {
            tema_uso = false; tema_abajo_t = now;
            tema_doble = tema_solto_t && now - tema_solto_t < TEMA_DOBLE_MS;   // v10.6: segundo toque a tiempo
            if (tema_doble) tema_solto_t = 0;
            return;
        }
        bool largo = tema_abajo_t && now - tema_abajo_t >= TEMA_LARGO_MS;
        tema_abajo_t = 0;
        if (tema_uso || largo) tema_doble = false;
        if (tema_uso) return;                          // TEMA + tecla: ya eligió el tema
        progreso = (progreso >= 120) ? -1 : progreso;
        if (largo) {                                   // v10.6: mantenido 1 s (sin tocar tecla) = apagar los de abajo
            aj.abajo_apagado = 1; tema_solto_t = 0; pitido(2); guardar_pronto();
            return;
        }
        if (aj.abajo_apagado) {                        // v10.6: apagados: un toque los vuelve a prender
            aj.abajo_apagado = 0; tema_solto_t = 0; pitido(1); guardar_pronto();
            return;
        }
        if (config_abajo) {                            // v10.3: CONFIG + TEMA = siguiente fijo (0-9)
            config_uso = true; aj.tema = (aj.tema < 9) ? aj.tema + 1 : 0;
            pitido(1); guardar_pronto();
            return;
        }
        if (tema_doble) {                              // v10.6: dos toques = «al tocar»
            tema_doble = false; aj.tema = TEMA_TOCAR; pitido(2); guardar_pronto();
            return;
        }
        tema_solto_t = now;                            // un toque: espera por si llega el segundo (atender_tema)
        return;
    }
    if (i == 3 && !abajo) {                            // v10.7: METRÓNOMO soltado
        bool contaba = metro_abajo_t != 0;
        metro_abajo_t = 0;
        if (!contaba || metro_largo) return;           // fue TAP (con CONFIG), Clic o ya se apagó al mantenerlo
        if (metro_doble) { metro_doble = false; a_rp_cc(109, 2); return; }   // dos toques: luces y sonido / solo sonido
        metro_solto_t = now;                           // un toque: espera por si llega el segundo
        return;
    }
    if (!abajo) return;
    if (bloqueo && sistema == SIS_MUSICAL) { pitido(4); return; }
    switch (i) {
        case 3:
            if (config_abajo) {                         // v10.5: CONFIG + METRÓNOMO = un golpe de TAP TEMPO
                config_uso = true; a_rp_cc(108, 127); pitido(1); break;
            }
            if (multi) { a_rp_cc(107, 127); break; }   // v10.4: en Multipistas = Clic sí/no (pita la RP)
            metro_abajo_t = now; metro_largo = false;  // v10.7: los toques se cuentan al soltar (atender_metro)
            metro_doble = metro_solto_t && now - metro_solto_t < TEMA_DOBLE_MS;
            if (metro_doble) metro_solto_t = 0;
            break;
        case 1:                                        // BATOCERA
            if (sistema == SIS_BATOCERA) {             // reiniciar la RP en el modo musical
                if (reiniciando) return;
                reiniciando = true; reinicio_t = now;
                a_pico2(0xE2, 0);                      // la Pico 2 olvida el BATOCERA del encendido
                orden_batocera(BOTON_REINICIAR);       // Batocera se reinicia (y vuelve a RP MIDI Studio)
                avisar(led.Color(170, 0, 255), 3);
            } else if (sistema != SIS_MUSICAL) {
                pitido(4);
            } else if (config_abajo) {                 // v10.2: el botón de la Pico 2 GP21 hace de GIRAR
                config_uso = true; dos_jugadores();
            } else {
                girar();
            }
            break;
    }
}

void atender_sistema(unsigned long now) {
    // APAGAR mantenido: un pitido por segundo; a los 10 s, apagado seguro
    if (apagar_t && !apagado_pedido) {
        int seg = (now - apagar_t) / 1000;
        if (seg != apagar_seg) { apagar_seg = seg; if (seg < 10) pitido(1); }
        if (seg >= 10) {
            apagado_pedido = true;
            pitido_largo();
            callar_todo();
            if (sistema == SIS_BATOCERA) orden_batocera(BOTON_APAGAR);
            else a_rp_cc(103, 127);
        }
    }
    // Batocera -> musical: la Pico 1 vuelve a empezar enseguida para presentarse otra vez como MIDI antes de que
    // la RP termine de reiniciar (así la RP ya no salta a Batocera)
    if (reiniciando && now - reinicio_t > 1500) rp2040.reboot();
    if (orden_t && now - orden_t > 600) {              // suelta el botón de orden
        botones[0] &= ~((1UL << BOTON_APAGAR) | (1UL << BOTON_REINICIAR));
        mando_sucio[0] = true;
        orden_t = 0;
    }
    // En modo mando, recordarle a la RP cada 2 s (por si se reinició)
    static unsigned long ult = 0;
    if (sistema == SIS_MANDO && now - ult > 2000) { ult = now; avisar_modo_rp(); }
    enviar_mandos();
}

// v10.6: un toque a TEMA sin segundo toque = siguiente tema animado (se espera TEMA_DOBLE_MS por el segundo).
// v10.7: METRÓNOMO: un toque sin segundo = solo luces (CC 109 = 1); mantenido 3 s = todo apagado (CC 109 = 3).
void atender_metro(unsigned long now) {
    if (metro_abajo_t && !metro_largo && now - metro_abajo_t >= METRO_LARGO_MS) {
        metro_largo = true; metro_doble = false; metro_solto_t = 0;
        a_rp_cc(109, 3);
    }
    if (metro_solto_t && now - metro_solto_t >= TEMA_DOBLE_MS) {
        metro_solto_t = 0;
        a_rp_cc(109, 1);
    }
}

void atender_tema(unsigned long now) {
    if (tema_solto_t && now - tema_solto_t >= TEMA_DOBLE_MS) {
        tema_solto_t = 0;
        aj.tema = (aj.tema >= 10 && aj.tema < 29) ? aj.tema + 1 : 10;   // v10.3: solo = siguiente animado
        pitido(1); guardar_pronto();
    }
}

// ---------------------------------------------------------------- arranque y ciclo
void setup() {
    EEPROM.begin(4096);
    enlace.begin(BAUDIOS);
    esp.begin(BAUDIOS_ESP);
    for (int i = 0; i < N_LOCAL; i++) pinMode(i, INPUT_PULLUP);
    pinMode(PIN_GIRAR, INPUT_PULLUP);
    for (int i = 0; i < N_PED; i++) if (PIN_PEDAL[i] >= 0) pinMode(PIN_PEDAL[i], INPUT_PULLUP);
    for (int i = 0; i < N_MOVIDAS; i++) pinMode(MOVIDA_PIN[i], INPUT_PULLUP);
    pinMode(PIN_ZUMBADOR, OUTPUT);
    digitalWrite(PIN_ZUMBADOR, LOW);
    led.begin();
    led.setBrightness(60);
    led.clear();
    led.show();
    memset(tecla, 0, sizeof(tecla));
    memset(sonando, 0, sizeof(sonando));
    memset(extra, 0, sizeof(extra));
    ee_cargar();
    calcular_orden();
    randomSeed(rp2040.hwrand32() ^ micros());

    // v9.3: la Pico 2 dice en su latido si se encendió con BATOCERA apretado (espera hasta 0,8 s)
    // v9.9: siempre empieza en el canal 10 (el canal que elijas dura hasta apagar)
    aj.canal = 10;
    // v10.4: y siempre en Do central (tecla 1 = nota 60); después se cambia con CONFIG como siempre
    aj.oct[0] = aj.oct[1] = 0;
    aj.tr[0] = aj.tr[1] = 0;
    if (aj.canal2 == aj.canal) aj.canal2 = (aj.canal % 16) + 1;
    unsigned long t0 = millis();
    uint8_t prev = 0;
    while (millis() - t0 < 800) {
        if (!enlace.available()) continue;
        uint8_t b = enlace.read();
        if (prev == 0xFE) { pico2_viva = true; pico2_t = millis(); break; }   // v9.9: sin Batocera
        prev = b;
    }

    TinyUSBDevice.setManufacturerDescriptor("RP MIDI Studio");
    if (sistema == SIS_BATOCERA) {
        TinyUSBDevice.setProductDescriptor("RP-PANEL-30 Mandos");
        for (int j = 0; j < 2; j++) {
            mando_usb[j].setReportDescriptor(desc_mando, sizeof(desc_mando));
            mando_usb[j].setPollInterval(2);
            mando_usb[j].setStringDescriptor(j ? "RP-PANEL-30 Jugador 2" : "RP-PANEL-30 Jugador 1");
            mando_usb[j].begin();
        }
    } else {
        TinyUSBDevice.setProductDescriptor(NOMBRE_DISPOSITIVO);
        usb_midi.setStringDescriptor(NOMBRE_DISPOSITIVO);
        usb_midi.begin();
    }
    if (TinyUSBDevice.mounted()) {                     // si el USB ya se había presentado, de nuevo con lo de ahora
        TinyUSBDevice.detach();
        delay(10);
        TinyUSBDevice.attach();
    }
    arranque_t = millis();
    if (sistema == SIS_BATOCERA) avisar(led.Color(170, 0, 255), 3);
    else avisar(led.Color(0, 160, 0), 1);
    esp_estado();
}

bool crudo_l[N_LOCAL], estable_l[N_LOCAL];
unsigned long t_l[N_LOCAL];
bool crudo_m[N_MOVIDAS], estable_m[N_MOVIDAS];   // v10.0
unsigned long t_m[N_MOVIDAS];
uint8_t enl_buf[2];
int enl_n = 0;

void loop() {
    unsigned long now = millis();

    // MIDI que llega por USB (RP o PC) y del ESP32 (respaldo, ajustes de la web, MIDI del celular por BLE)
    if (sistema != SIS_BATOCERA) while (usb_midi.available()) midi_entrante(rx_usb, (uint8_t)usb_midi.read(), false);
    while (esp.available()) midi_entrante(rx_esp, (uint8_t)esp.read(), true);

    // v9.2: cada segundo se repite el modo al ESP (por si arrancó después o se reinició)
    static unsigned long esp_ult = 0;
    if (now - esp_ult > 1000) { esp_ult = now; esp_estado(); }
    if (ble_conectado && now - esp_t > 5000) ble_conectado = false;   // el ESP se calló

    // Teclas de la Pico 2 (por UART): 0xF1/0xF0 + tecla 0..14; 0xFE = latido
    while (enlace.available()) {
        uint8_t b = enlace.read();
        if (b >= 0xF0) { enl_buf[0] = b; enl_n = 1; continue; }
        if (enl_n == 1) {
            enl_n = 0;
            if (enl_buf[0] == 0xFE) { pico2_viva = true; pico2_t = now; }
            else if (b < N_LOCAL) {
                pico2_viva = true; pico2_t = now;
                if (!es_movida(15 + b)) cambio_tecla(15 + b, enl_buf[0] == 0xF1);   // v10.0: las movidas no
            }
            else if (b < N_LOCAL + 5) { pico2_viva = true; pico2_t = now; extra_cambio(b - N_LOCAL, enl_buf[0] == 0xF1); }
        }
    }
    if (pico2_viva && now - pico2_t > 1500) {           // la Pico 2 se calló: suelta sus teclas
        pico2_viva = false;
        for (int i = 15; i < N_KEYS; i++) if (!es_movida(i)) cambio_tecla(i, false);
        for (int i = 0; i < 5; i++) if (extra[i]) extra_cambio(i, false);
    }

    // Teclas propias (GP0 a GP14 = teclas físicas 0 a 14)
    for (int i = 0; i < N_LOCAL; i++) {
        bool r = digitalRead(i);
        if (r != crudo_l[i]) { crudo_l[i] = r; t_l[i] = now; }
        if (now - t_l[i] > DEBOUNCE_MS && (!r) != estable_l[i]) { estable_l[i] = !r; cambio_tecla(i, estable_l[i]); }
    }
    // v10.0: las 4 teclas de la Pico 2 que ahora van en GPIO de la Pico 1
    for (int i = 0; i < N_MOVIDAS; i++) {
        bool r = digitalRead(MOVIDA_PIN[i]);
        if (r != crudo_m[i]) { crudo_m[i] = r; t_m[i] = now; }
        if (now - t_m[i] > DEBOUNCE_MS && (!r) != estable_m[i]) { estable_m[i] = !r; cambio_tecla(MOVIDA_TECLA[i], estable_m[i]); }
    }

    atender_config(now);
    atender_sistema(now);
    {                                                   // v9.2: botón GIRAR (con Config = 2 jugadores)
        bool c;
        bool v = leer_boton(b_girar, now, c);
        if (c && v) {
            if (bloqueo || sistema != SIS_MUSICAL) pitido(4);
            else if (config_abajo) { config_uso = true; dos_jugadores(); }
            else girar();
        }
    }
    for (int p = 0; p < N_PED; p++) {
        if (b_pedal[p].pin < 0) continue;               // v10.0: pedales 2 y 3 quitados
        bool c;
        bool v = leer_boton(b_pedal[p], now, c);
        if (c) cambio_tecla(N_KEYS + p, v);
    }

    // Esperas de dos tiempos: se cancelan solas a los 8 s
    if (espera != F_NADA && now - espera_t > 8000) { espera = F_NADA; pitido(2); }

    // Rasgueo pendiente
    for (int p = 0; p < pend_n;) {
        if ((long)(now - pend[p].t) >= 0) { nota_on(pend[p].canal, pend[p].nota, pend[p].vel); pend[p] = pend[--pend_n]; }
        else p++;
    }

    // Sustain que se desvanece: baja la expresión (CC11) durante el tiempo elegido y luego suelta las notas
    if (sus_corriendo) {
        unsigned long dur = (unsigned long)aj.sustain * 400;
        unsigned long pas = now - sus_inicio;
        if (dur == 0 || pas >= dur) { expresion(0); sus_soltar(false); }   // v10.6: termina en silencio
        else {
            static unsigned long ult = 0;
            if (now - ult >= 40) { ult = now; expresion((uint8_t)(127 - (127UL * pas) / dur)); }
        }
    }

    if (expr_pend && now - expr_t >= EXPR_VOLVER_MS) { expr_pend = false; expresion(127); }
    atender_arp(now);
    atender_tema(now);
    atender_metro(now);
    atender_pitido(now);
    pintar_led(now);

    if (ee_sucio && now - ee_t > 2000 && teclas_apretadas() == 0) ee_guardar_todo();
}
#endif
