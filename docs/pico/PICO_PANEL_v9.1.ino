// ============================================================================
// Panel de 30 teclas v9.1 para RP MIDI Studio: UN solo .ino para las dos Pico.
// v9.1: el equipo conectado puede pedir un canal al conectarse (CC 113 por el canal 16, valor 1-16). El cartucho
//       ESP32 (batería) pide el canal 10. Es temporal: no se guarda, y al desconectar el USB vuelve tu canal.
// Arduino IDE: placa "Raspberry Pi Pico" (arduino-pico de Earle Philhower), Tools > USB Stack = "Adafruit TinyUSB".
// Librerías: Adafruit TinyUSB, EEPROM (vienen con la placa) y Adafruit NeoPixel (Administrador de bibliotecas).
//
// ANTES DE SUBIRLO elige el papel de esta Pico:
//   ROL_PICO 1 -> Pico de ABAJO (teclas 1 a 15). Es la que va por USB a la RP (se llama «RP-PANEL-30»),
//                 lleva el botón Config, los 3 pedales, el LED WS2812B y el zumbador. Hace todo el trabajo.
//   ROL_PICO 2 -> Pico de ARRIBA (teclas 16 a 30). Solo lee sus 15 teclas y se las pasa a la Pico 1 por UART.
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
// ============================================================================ PICO 2: solo teclas
SerialPIO enlace(26, 27, 32);
bool estable[N_LOCAL], crudo[N_LOCAL];
unsigned long t_cambio[N_LOCAL];
unsigned long ultimo_latido = 0;

void setup() {
    enlace.begin(BAUDIOS);
    for (int i = 0; i < N_LOCAL; i++) { pinMode(i, INPUT_PULLUP); estable[i] = false; crudo[i] = true; t_cambio[i] = 0; }
    pinMode(LED_BUILTIN, OUTPUT);
}

void loop() {
    unsigned long now = millis();
    for (int i = 0; i < N_LOCAL; i++) {
        bool r = digitalRead(i);
        if (r != crudo[i]) { crudo[i] = r; t_cambio[i] = now; }
        if (now - t_cambio[i] > DEBOUNCE_MS && (!r) != estable[i]) {
            estable[i] = !r;
            uint8_t m[2] = {(uint8_t)(estable[i] ? 0xF1 : 0xF0), (uint8_t)i};   // 0xF1 = apretada, 0xF0 = suelta
            enlace.write(m, 2);
        }
    }
    if (now - ultimo_latido > 250) {                    // latido: la Pico 1 sabe que la Pico 2 está viva
        uint8_t m[2] = {0xFE, 0};
        enlace.write(m, 2);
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
const int PIN_CONFIG = 19;
const int PIN_PEDAL[3] = {18, 20, 21};
const int PIN_WS2812 = 16;                     // WS2812B: DIN al GP16, 5 V a VBUS (pin 40), GND
const int PIN_ZUMBADOR = 17;                // zumbador activo de 2 patas: roja al GP17, negra a GND

Adafruit_NeoPixel led(1, PIN_WS2812, NEO_GRB + NEO_KHZ800);

const int N_KEYS = 30;
const int N_PED = 3;
const int MAX_NOTAS = 4;
const uint8_t CANAL_RP = 16;                // canal para hablar con la RP (no suena)

// ---------------------------------------------------------------- funciones (Config + tecla física)
enum Fun : uint8_t {
    F_NADA, F_OCT_I_M, F_OCT_I_P, F_ARP, F_OCT_D_M, F_OCT_D_P, F_LIBRE,
    F_TR_I_M, F_TR_I_P, F_RASGUEO, F_TR_D_M, F_TR_D_P, F_LAYER,
    F_VOL_M, F_VOL_P, F_SUS_M, F_SUS_P, F_CANAL, F_ESCALA,
    F_SPLIT, F_ACORDE, F_GRABAR, F_GIRAR, F_GUARDAR, F_CARGAR,
    F_LED, F_ZUMB, F_FUERZA_M, F_FUERZA_P, F_HUMANIZAR, F_BLOQUEO,
    F_PEDAL_SUSTAIN, F_TOTAL
};
// Fila de abajo primero (tecla física 0 = abajo a la izquierda).
const uint8_t FUN_TECLA[N_KEYS] = {
    F_OCT_I_M, F_OCT_I_P, F_ARP,     F_OCT_D_M, F_OCT_D_P, F_LIBRE,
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
    40, 43, 45, 47, 48, 50,      // tarola 2, tom piso 2, tom grave, tom medio, tom medio 2, tom agudo
    62, 63, 64, 60, 61, 75,      // conga muda, conga abierta, tumba, bongó agudo, bongó grave, claves
    65, 66, 56, 73, 74, 69,      // timbal agudo, timbal grave, cencerro, güiro corto, güiro largo, güira
    49, 57, 51, 53, 55, 71};     // crash 1, crash 2, ride, campana ride, splash, pito
// 15 percusiones en una mitad del split (filas de 3, la 1 abajo a la izquierda de esa mitad).
const uint8_t BATERIA_15[15] = {
    36, 38, 42,                  // bombo, tarola, hi-hat cerrado
    37, 40, 35,                  // aro, tarola 2, bombo 2
    43, 47, 48,                  // tom grave, tom medio, tom agudo
    44, 46, 59,                  // hi-hat pedal, hi-hat abierto, ride 2
    49, 51, 57};                 // crash, ride, crash 2

// ---------------------------------------------------------------- ajustes que se guardan
struct Ajustes {
    uint8_t canal = 1;           // 1..16
    uint8_t escala = 0;          // 0..29
    int8_t oct[2] = {0, 0};      // por mitad (izquierda, derecha); sin split se mueven juntas
    int8_t tr[2] = {0, 0};
    uint8_t sustain = 0;         // pasos de 0,4 s (0 = apagado, máx. 25 = 10 s)
    uint8_t giro = 0;            // 0..3 = 0º, 90º, 180º, 270º en sentido horario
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
bool apagado_armado = false;
unsigned long apagado_t = 0;
bool estilos = false;                       // la RP está en Estilos «solo acordes»: las teclas mandan su número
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

void pintar_led(unsigned long now) {
    static unsigned long ultimo = 0;
    if (now - ultimo < 40) return;
    ultimo = now;
    uint32_t c;
    bool parpadeo = (now / 250) % 2;
    if (!aj.led_on) c = 0;
    else if (apagado_armado) c = parpadeo ? led.Color(255, 0, 0) : 0;
    else if (grabando) c = parpadeo ? led.Color(255, 0, 0) : led.Color(40, 0, 0);
    else if (espera != F_NADA || espera_pedal != 255) c = led.Color(255, 160, 0);
    else if (config_abajo) c = led.Color(0, 80, 255);
    else if (bloqueo) c = led.Color(120, 0, 160);
    else if (!pico2_viva) c = parpadeo ? led.Color(255, 60, 0) : 0;
    else if (estilos) c = led.Color(0, 160, 160);
    else if (aj.canal == 10) c = led.Color(160, 80, 0);
    else c = led.Color(0, 60, 0);
    led.setPixelColor(0, c);
    led.show();
}

// ---------------------------------------------------------------- MIDI
void midi3(uint8_t st, uint8_t d1, uint8_t d2) {
    uint8_t m[3] = {st, d1, d2};
    usb_midi.write(m, 3);
}
void nota_on(uint8_t canal, uint8_t nota, uint8_t vel) {
    midi3(0x90 | (canal - 1), nota, vel);
    canales_usados |= (1 << (canal - 1));
}
void nota_off(uint8_t canal, uint8_t nota) { midi3(0x80 | (canal - 1), nota, 0); }
void cc(uint8_t canal, uint8_t num, uint8_t val) { midi3(0xB0 | (canal - 1), num, val); }

void a_rp_cc(uint8_t num, uint8_t val) { cc(CANAL_RP, num, val); }

void expresion(uint8_t v) {
    if (v == ultimo_expr) return;
    ultimo_expr = v;
    for (int c = 0; c < 16; c++) if (canales_usados & (1 << c)) cc(c + 1, 11, v);
}

void sus_soltar_todo() {
    for (int i = 0; i < sus_n; i++) nota_off(sus_canal[i], sus_nota[i]);
    sus_n = 0;
    sus_corriendo = false;
    expresion(127);
}

void panico() {
    sus_n = 0;
    sus_corriendo = false;
    pend_n = 0;
    arp_n = 0;
    if (arp_sonando >= 0) { nota_off(arp_sonando_canal, arp_sonando); arp_sonando = -1; }
    for (int c = 1; c <= 15; c++) { cc(c, 64, 0); cc(c, 123, 0); cc(c, 120, 0); cc(c, 11, 127); }
    ultimo_expr = 127;
    for (int i = 0; i < N_KEYS + N_PED; i++) sonando[i].n = 0;
    grabando = false;
    espera = F_NADA;
    espera_pedal = 255;
    pitido(3);
}

// ---------------------------------------------------------------- EEPROM
bool ee_sucio = false;
unsigned long ee_t = 0;
void guardar_pronto() { ee_sucio = true; ee_t = millis(); }

void ee_escribir(int dir, const void *p, int n) {
    const uint8_t *b = (const uint8_t *)p;
    for (int i = 0; i < n; i++) EEPROM.write(dir + i, b[i]);
}
void ee_leer(int dir, void *p, int n) {
    uint8_t *b = (uint8_t *)p;
    for (int i = 0; i < n; i++) b[i] = EEPROM.read(dir + i);
}
// Canal pedido por el equipo (v9.1): mientras dure, en la memoria se guarda el canal tuyo, no el pedido.
bool canal_temporal = false;
uint8_t canal_tuyo = 1;

void ee_guardar_todo() {
    uint16_t m = MAGIA;
    ee_escribir(EE_MAGIA, &m, 2);
    uint8_t c = aj.canal;
    if (canal_temporal) aj.canal = canal_tuyo;
    ee_escribir(EE_AJUSTES, &aj, sizeof(aj));
    aj.canal = c;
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
    if (aj.canal < 1 || aj.canal > 16) aj.canal = 1;
    if (aj.escala > 29) aj.escala = 0;
    if (aj.giro > 3) aj.giro = 0;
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
    uint8_t led_on = aj.led_on, zumb_on = aj.zumb_on;
    ee_leer(EE_MEMORIAS + m * MEM_TAM + 1, &aj, sizeof(aj));
    aj.led_on = led_on;
    aj.zumb_on = zumb_on;
    guardar_pronto();
    pitido(1);
    return true;
}

// ---------------------------------------------------------------- orden de las notas según el giro
void calcular_orden() {
    // Coordenadas que ve el músico con el panel girado: x a la derecha, y hacia arriba.
    int ancho = (aj.giro % 2) ? 5 : 6;
    for (int k = 0; k < N_KEYS; k++) {
        int c = k % 6, r = k / 6, x, y;
        switch (aj.giro) {
            case 1:  x = r;     y = 5 - c; break;      // 90º horario
            case 2:  x = 5 - c; y = 4 - r; break;      // 180º
            case 3:  x = 4 - r; y = c;     break;      // 270º
            default: x = c;     y = r;     break;
        }
        orden[k] = y * ancho + x;
        mitad_de[k] = (c < 3) ? 0 : 1;                 // el corte del split es físico: 3 + 3 columnas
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
        if (con_sustain && sus_n < MAX_SUS) { sus_nota[sus_n] = s.nota[i]; sus_canal[sus_n] = s.canal[i]; sus_n++; }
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

// ---------------------------------------------------------------- grabar acordes
void grabar_tecla(int dest) {
    // Primer toque = destino. Luego hasta 4 notas. Se guarda al llegar a 4 o al tocar otra vez el destino.
    if (graba_dest < 0) {
        graba_dest = dest;
        graba.n = 0;
        pitido(1);
        return;
    }
    uint8_t canal = aj.canal, nota;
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
    nota_on(canal, nota, velocidad());                 // se oye lo que grabas
    nota_off(canal, nota);
    if (graba.n < MAX_NOTAS) graba.notas[graba.n++] = nota;
    if (graba.n == MAX_NOTAS) {
        acordes[aj.canal - 1][graba_dest] = graba;
        graba_dest = -1;
        pitido(2);
        guardar_pronto();
    }
}

// ---------------------------------------------------------------- funciones
void cambiar_oct(int lado, int d) {
    if (aj.split == 0) { aj.oct[0] = aj.oct[1] = constrain(aj.oct[0] + d, -4, 4); }
    else aj.oct[lado] = constrain(aj.oct[lado] + d, -4, 4);
    pitido(1);
}
void cambiar_tr(int lado, int d) {
    if (aj.split == 0) { aj.tr[0] = aj.tr[1] = constrain(aj.tr[0] + d, -12, 12); }
    else aj.tr[lado] = constrain(aj.tr[lado] + d, -12, 12);
    pitido(1);
}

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
        case F_GIRAR: aj.giro = (aj.giro + 1) % 4; calcular_orden(); pitido(aj.giro + 1); break;
        case F_LED: aj.led_on = !aj.led_on; break;
        case F_ZUMB: aj.zumb_on = !aj.zumb_on; if (aj.zumb_on) pitido(1); break;
        case F_FUERZA_M: aj.fuerza = max(10, aj.fuerza - 15); pitido(1); break;
        case F_FUERZA_P: aj.fuerza = min(127, aj.fuerza + 15); pitido(aj.fuerza == 127 ? 3 : 1); break;
        case F_HUMANIZAR: aj.humanizar = !aj.humanizar; pitido(aj.humanizar ? 1 : 2); break;
        case F_BLOQUEO: bloqueo = !bloqueo; pitido(bloqueo ? 3 : 1); break;
        case F_CANAL: case F_ESCALA: case F_SPLIT: case F_GUARDAR: case F_CARGAR:
        case F_RASGUEO: case F_ARP: case F_LAYER:
            espera = f; espera_t = millis(); pitido(1); return;   // la siguiente tecla elige
        case F_LIBRE: default: pitido(4); return;
    }
    guardar_pronto();
}

// Segunda parte de las funciones de dos tiempos: n = número de la tecla (1 = abajo a la izquierda)
void elegir(uint8_t f, int n) {
    switch (f) {
        case F_CANAL: if (n > 16) { pitido(4); return; } aj.canal = n; canal_temporal = false; break;
        case F_ESCALA: aj.escala = n - 1; break;
        case F_SPLIT:
            if (n > 10) { pitido(4); return; }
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
        elegir(espera, numero_tecla(dest));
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
    if (estilos) {                                       // Estilos de la RP: solo acordes, la tecla no suena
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
    if (estilos && dest < N_KEYS) { midi3(0x80 | (CANAL_RP - 1), orden[dest], 0); return; }
    if (sonando[dest].n) callar(dest);
}

void cambio_tecla(int dest, bool abajo) {
    if (tecla[dest] == abajo) return;
    tecla[dest] = abajo;
    if (abajo) tecla_abajo(dest);
    else tecla_arriba(dest);
}

// ---------------------------------------------------------------- MIDI que llega de la RP
uint8_t rx_st = 0, rx_d[2];
int rx_n = 0;
bool rx_sysex = false;
uint8_t sx[8200];
int sx_n = 0;

void mandar_respaldo() {
    // F0 7D 02 <EEPROM en nibbles> F7
    uint8_t cab[3] = {0xF0, 0x7D, 0x02};
    usb_midi.write(cab, 3);
    for (int i = 0; i < EE_FIN; i++) {
        uint8_t b = EEPROM.read(i);
        uint8_t m[2] = {(uint8_t)(b >> 4), (uint8_t)(b & 15)};
        while (usb_midi.write(m, 2) == 0) delay(1);
        if ((i & 31) == 31) delay(1);
    }
    uint8_t fin = 0xF7;
    usb_midi.write(&fin, 1);
}

void recibir_respaldo() {
    // sx = 7D 03 <nibbles>
    int n = (sx_n - 2) / 2;
    if (n < EE_FIN) { pitido(4); return; }
    for (int i = 0; i < EE_FIN; i++) EEPROM.write(i, (uint8_t)(((sx[2 + 2 * i] & 15) << 4) | (sx[3 + 2 * i] & 15)));
    EEPROM.commit();
    ee_cargar();
    calcular_orden();
    pitido(2);
}

void midi_entrante(uint8_t b) {
    if (b == 0xF0) { rx_sysex = true; sx_n = 0; return; }
    if (rx_sysex) {
        if (b == 0xF7) {
            rx_sysex = false;
            if (sx_n >= 2 && sx[0] == 0x7D && sx[1] == 0x01) mandar_respaldo();
            else if (sx_n >= 2 && sx[0] == 0x7D && sx[1] == 0x03) recibir_respaldo();
            return;
        }
        if (b & 0x80) { rx_sysex = false; }
        else { if (sx_n < (int)sizeof(sx)) sx[sx_n++] = b; return; }
    }
    if (b >= 0xF8) return;                              // reloj y tiempo real: se ignoran
    if (b & 0x80) { rx_st = b; rx_n = 0; return; }
    if (!rx_st) return;
    rx_d[rx_n++] = b;
    uint8_t tipo = rx_st & 0xF0;
    int largo = (tipo == 0xC0 || tipo == 0xD0) ? 1 : 2;
    if (rx_n < largo) return;
    rx_n = 0;
    if (tipo == 0xB0 && (rx_st & 0x0F) == CANAL_RP - 1) {
        static uint8_t msb = 12;
        if (rx_d[0] == 110) {
            bool nuevo = rx_d[1] >= 64;
            if (nuevo != estilos) { for (int i = 0; i < N_KEYS + N_PED; i++) if (sonando[i].n) callar(i); }
            estilos = nuevo;
        } else if (rx_d[0] == 113 && rx_d[1] >= 1 && rx_d[1] <= 16) {   // v9.1: el equipo pide un canal
            if (!canal_temporal) canal_tuyo = aj.canal;
            if (aj.canal != rx_d[1]) {
                for (int i = 0; i < N_KEYS + N_PED; i++) if (sonando[i].n) callar(i);
                aj.canal = rx_d[1];
                pitido(1);
            }
            canal_temporal = (aj.canal != canal_tuyo);
        } else if (rx_d[0] == 111) msb = rx_d[1];
        else if (rx_d[0] == 112) {
            float t = ((msb << 7) | rx_d[1]) / 10.0;
            if (t >= 20 && t <= 400) tempo = t;
        }
    }
}

// ---------------------------------------------------------------- Config y pedales (con antirrebote)
struct Boton { int pin; bool crudo, estable; unsigned long t; };
Boton b_config = {PIN_CONFIG, false, false, 0};
Boton b_pedal[N_PED] = {{18, false, false, 0}, {20, false, false, 0}, {21, false, false, 0}};

bool leer_boton(Boton &b, unsigned long now, bool &cambio) {
    bool v = !digitalRead(b.pin);
    cambio = false;
    if (v != b.crudo) { b.crudo = v; b.t = now; }
    if (now - b.t > 20 && b.crudo != b.estable) { b.estable = b.crudo; cambio = true; }
    return b.estable;
}

void atender_config(unsigned long now) {
    bool cambio;
    bool abajo = leer_boton(b_config, now, cambio);
    if (cambio && abajo) {
        if (apagado_armado) {                          // toque de confirmación del apagado
            apagado_armado = false;
            a_rp_cc(103, 127);
            pitido_largo();
            return;
        }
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
    static int aviso_seg = 0;                          // pitidos de aviso en los segundos 7, 8 y 9
    if (!config_abajo || config_uso) aviso_seg = 0;
    else if (!apagado_armado) {
        int seg = (now - config_t) / 1000;
        if (seg >= 7 && seg <= 9 && seg != aviso_seg) { aviso_seg = seg; pitido(1); }
    }
    if (config_abajo && !config_uso && now - config_t > 10000 && !apagado_armado) {
        apagado_armado = true;                         // 10 s solo: pide confirmar con otro toque
        apagado_t = now;
        config_uso = true;
        pitido(5);
    }
    if (apagado_armado && !config_abajo && now - apagado_t > 15000) { apagado_armado = false; pitido(2); }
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

// ---------------------------------------------------------------- arranque y ciclo
void setup() {
    TinyUSBDevice.setManufacturerDescriptor("RP MIDI Studio");
    TinyUSBDevice.setProductDescriptor(NOMBRE_DISPOSITIVO);
    usb_midi.setStringDescriptor(NOMBRE_DISPOSITIVO);
    usb_midi.begin();
    EEPROM.begin(4096);
    enlace.begin(BAUDIOS);
    for (int i = 0; i < N_LOCAL; i++) pinMode(i, INPUT_PULLUP);
    pinMode(PIN_CONFIG, INPUT_PULLUP);
    for (int i = 0; i < N_PED; i++) pinMode(PIN_PEDAL[i], INPUT_PULLUP);
    pinMode(PIN_ZUMBADOR, OUTPUT);
    digitalWrite(PIN_ZUMBADOR, LOW);
    led.begin();
    led.setBrightness(60);
    memset(tecla, 0, sizeof(tecla));
    memset(sonando, 0, sizeof(sonando));
    ee_cargar();
    calcular_orden();
    randomSeed(analogRead(26) ^ micros());
    pitido(1);
}

bool crudo_l[N_LOCAL], estable_l[N_LOCAL];
unsigned long t_l[N_LOCAL];
uint8_t enl_buf[2];
int enl_n = 0;

void loop() {
    unsigned long now = millis();

    // MIDI de la RP
    while (usb_midi.available()) midi_entrante((uint8_t)usb_midi.read());

    // v9.1: al desconectar el USB (cambio de cartucho) vuelve el canal tuyo
    static bool montado = false;
    bool m_ahora = TinyUSBDevice.mounted();
    if (montado && !m_ahora && canal_temporal) {
        for (int i = 0; i < N_KEYS + N_PED; i++) if (sonando[i].n) callar(i);
        aj.canal = canal_tuyo;
        canal_temporal = false;
    }
    montado = m_ahora;

    // Teclas de la Pico 2 (por UART): 0xF1/0xF0 + tecla 0..14; 0xFE = latido
    while (enlace.available()) {
        uint8_t b = enlace.read();
        if (b >= 0xF0) { enl_buf[0] = b; enl_n = 1; continue; }
        if (enl_n == 1) {
            enl_n = 0;
            if (enl_buf[0] == 0xFE) { pico2_viva = true; pico2_t = now; }
            else if (b < N_LOCAL) { pico2_viva = true; pico2_t = now; cambio_tecla(15 + b, enl_buf[0] == 0xF1); }
        }
    }
    if (pico2_viva && now - pico2_t > 1500) {           // la Pico 2 se calló: suelta sus teclas
        pico2_viva = false;
        for (int i = 15; i < N_KEYS; i++) cambio_tecla(i, false);
    }

    // Teclas propias (GP0 a GP14 = teclas físicas 0 a 14)
    for (int i = 0; i < N_LOCAL; i++) {
        bool r = digitalRead(i);
        if (r != crudo_l[i]) { crudo_l[i] = r; t_l[i] = now; }
        if (now - t_l[i] > DEBOUNCE_MS && (!r) != estable_l[i]) { estable_l[i] = !r; cambio_tecla(i, estable_l[i]); }
    }

    atender_config(now);
    for (int p = 0; p < N_PED; p++) {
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
        if (dur == 0 || pas >= dur) sus_soltar_todo();
        else {
            static unsigned long ult = 0;
            if (now - ult >= 40) { ult = now; expresion((uint8_t)(127 - (127UL * pas) / dur)); }
        }
    }

    atender_arp(now);
    atender_pitido(now);
    pintar_led(now);

    if (ee_sucio && now - ee_t > 2000 && teclas_apretadas() == 0) ee_guardar_todo();
}
#endif
