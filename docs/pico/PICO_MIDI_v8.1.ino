// ============================================================================
// Pico MIDI v8.1 para RP MIDI Studio: UNA sola versión para las dos Pico. 30 teclas mecánicas (15 por Pico).
// Parte de PICO_MIDI_v7.0. Arduino IDE: placa "Raspberry Pi Pico" (arduino-pico de Earle Philhower),
// Tools > USB Stack = "Adafruit TinyUSB". Librerías: Adafruit TinyUSB y EEPROM (vienen con la placa).
//
// ANTES DE SUBIRLO elige el papel de esta Pico:
//   ROL_PICO 1 -> Pico de ABAJO: 15 teclas (teclas 0 a 14, notas 60 a 74). Lleva ALT, CTRL y UNIFICAR.
//   ROL_PICO 2 -> Pico de ARRIBA: 15 teclas (teclas 15 a 29, notas 75 a 89). Recibe ALT y CTRL de la Pico 1.
//
// Panel de 6 columnas por 5 filas: la tecla 0 es la de abajo a la izquierda (nota 60) y se sube por filas de 6.
// Con ALT o CTRL sostenidos las teclas no suenan: hacen funciones (ver NOTAS_PICO_v8.1.md).
// ============================================================================
#define ROL_PICO 1

#include <Arduino.h>
#include <Adafruit_TinyUSB.h>
#include <EEPROM.h>
#include <SerialPIO.h>

#if ROL_PICO == 1
#define NOMBRE_DISPOSITIVO "RP-PICO-A"
#else
#define NOMBRE_DISPOSITIVO "RP-PICO-B"
#endif

// ---------------------------------------------------------------- pines
// Cada tecla va entre su GP y GND. La tecla local i va al GPi.
const int N_KEYS = 30;                      // teclas del panel completo (6 columnas x 5 filas)
const int MAX_LOCAL = 15;                   // teclas de cada Pico
const int MAX_NOTAS = 4;                    // notas por acorde
#if ROL_PICO == 1
const int N_LOCAL = 15, BASE = 0;           // teclas 0..14 = GP0..GP14
const int PIN_ALT = 19, PIN_CTRL = 20, PIN_UNIFICAR = 21;
SerialPIO enlace_rp(22, 26, 64);            // TX=GP22 -> GPIO15 de la RP, RX=GP26 <- GPIO14 de la RP
SerialPIO enlace_par(27, 28, 64);           // TX=GP27 -> GP27 de la Pico 2, RX=GP28 <- GP26 de la Pico 2
#else
const int N_LOCAL = 15, BASE = 15;          // teclas 15..29 = GP0..GP14
SerialPIO enlace_par(26, 27, 64);           // TX=GP26 -> GP28 de la Pico 1, RX=GP27 <- GP27 de la Pico 1
#endif
const unsigned long BAUDIOS = 230400;

Adafruit_USBD_MIDI usb_midi;

// ---------------------------------------------------------------- baterías (canal 9 y 10)
// Una nota por tecla (en el orden cromático del teclado). Los primeros 16 son los de la v7.0; edítalos a tu gusto.
const int DRUM_MAP_CH9[N_KEYS] = {64, 63, 62, 61, 35, 75, 61, 60, 66, 65, 67, 68, 56, 54, 70, 74,
                                  39, 41, 43, 45, 47, 48, 49, 50, 51, 52, 53, 55, 57, 58};
const int DRUM_MAP_CH10[N_KEYS] = {36, 38, 40, 42, 35, 37, 44, 46, 50, 48, 47, 45, 53, 51, 49, 57,
                                   39, 41, 43, 52, 54, 55, 56, 58, 59, 60, 61, 62, 63, 64};

struct Escala { int notas[12]; int tamano; };
const Escala SCALES[16] = {
    {{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}, 12},  // 0 Cromática
    {{0, 2, 4, 5, 7, 9, 11}, 7},                    // 1 Mayor
    {{0, 2, 3, 5, 7, 8, 10}, 7},                    // 2 Menor natural
    {{0, 2, 3, 5, 7, 9, 10}, 7},                    // 3 Dórica
    {{0, 1, 3, 5, 7, 8, 10}, 7},                    // 4 Frigia
    {{0, 2, 4, 6, 7, 9, 11}, 7},                    // 5 Lidia
    {{0, 2, 4, 5, 7, 9, 10}, 7},                    // 6 Mixolidia
    {{0, 1, 3, 5, 6, 8, 10}, 7},                    // 7 Locria
    {{0, 2, 3, 5, 7, 8, 11}, 7},                    // 8 Menor armónica
    {{0, 2, 3, 5, 7, 9, 11}, 7},                    // 9 Menor melódica
    {{0, 2, 4, 7, 9}, 5},                           // 10 Pentatónica mayor
    {{0, 3, 5, 7, 10}, 5},                          // 11 Pentatónica menor
    {{0, 3, 5, 6, 7, 10}, 6},                       // 12 Blues
    {{0, 1, 4, 5, 7, 8, 11}, 7},                    // 13 Flamenca
    {{0, 2, 4, 6, 8, 10}, 6},                       // 14 Tonos enteros
    {{0, 1, 3, 4, 6, 7, 9, 10}, 8}                  // 15 Disminuida
};

// ---------------------------------------------------------------- memoria (16 ranuras)
struct Acorde { uint8_t n; uint8_t notas[MAX_NOTAS]; };
struct SlotMemoria {
    uint16_t magic;
    uint8_t version;
    uint8_t escala;
    uint8_t canal;
    int8_t octava;
    int8_t transp;
    uint8_t sustain;            // 0 = apagado, si no el valor del CC64
    Acorde acordes[MAX_LOCAL];
    uint16_t crc;
};
const uint16_t SLOT_MAGIC = 0xA55A;
const uint8_t SLOT_VERSION = 4;
const int MAX_SLOTS = 16;
const int SLOT_SIZE = sizeof(SlotMemoria);
static_assert(MAX_SLOTS * sizeof(SlotMemoria) <= 4096, "Las ranuras no caben en la EEPROM");

// ---------------------------------------------------------------- estado
// Parámetros comunes: con las Pico unidas se comparten (el último que cambia los manda a la otra).
struct Comunes {
    uint8_t escala = 0;
    uint8_t canal = 1;
    int8_t octava = 0;
    int8_t transp = 0;
    uint8_t sustain = 0;        // 0 = apagado, si no el valor del CC64
    uint8_t split = 0;
    uint8_t espera_canal = 0;
    uint8_t espera_ranura = 0;  // 0, 'S' (guardar) o 'L' (cargar): la siguiente tecla 0 a 15 elige la ranura
};
Comunes cm;
uint8_t sustain_val = 127;
bool grabando = false;
int grabando_pad = -1;
Acorde acordes[MAX_LOCAL];      // los acordes SIEMPRE son independientes de cada Pico
bool rot = false;               // teclado girado 90º en sentido horario (solo cambia el orden de las notas)

// Unión: 0 = solo Pico 1, 1 = solo Pico 2, 2 = unidas (por defecto). Manda la Pico 1.
const uint8_t LINK_SOLO1 = 0, LINK_SOLO2 = 1, LINK_UNIDAS = 2;
uint8_t modo_union = LINK_UNIDAS;

// Modificadores: en la Pico 1 salen de sus botones; en la Pico 2 llegan por el enlace.
const uint8_t M_ALT = 1, M_CTRL = 2;
uint8_t mods = 0;
uint8_t mods_prev = 0;
unsigned long espera_canal_ini = 0;
const unsigned long ESPERA_CANAL_MS = 8000;
unsigned long espera_ranura_ini = 0;
const unsigned long APAGADO_MS = 5000;     // ALT + CTRL + UNIFICAR sostenidos

bool pad_estable[MAX_LOCAL];
bool pad_raw[MAX_LOCAL];
unsigned long pad_t[MAX_LOCAL];
bool fun_activa[MAX_LOCAL];               // la tecla mandó una función a la RP: al soltarla se avisa
const unsigned long DEBOUNCE_MS = 5;

uint8_t act_notas[MAX_LOCAL][MAX_NOTAS];  // notas sonando por tecla
uint8_t act_n[MAX_LOCAL] = {0};
uint8_t act_canal[MAX_LOCAL] = {0};       // canal con el que se tocaron (para soltarlas bien)

int espera_i = -1;                        // tecla con ALT sostenida para reiniciar (3 s) o borrar (15 s)
unsigned long espera_ini = 0;
bool espera_hecho = false;
bool reinicio_ajustes_hecho = false;
bool apagado_enviado = false;

bool rp_viva = false;                     // la RP contesta por UART: entonces todo va por UART y no por USB
unsigned long rp_viva_t = 0;

// ---------------------------------------------------------------- protocolo del enlace
// Trama: A5, destino, origen, tipo, largo, datos..., crc8 (de destino a datos). Destinos: 0 RP, 1 Pico 1, 2 Pico 2.
const uint8_t SYNC = 0xA5;
const uint8_t T_PAD = 'D';      // pad apretado o soltado: [idx, 1/0]            (a la RP)
const uint8_t T_NOTA = 'N';     // MIDI: [idx, estado, d1, d2]                   (a la RP)
const uint8_t T_MODS = 'K';     // modificadores: [bits, union, rp_viva]         (Pico 1 a Pico 2)
const uint8_t T_COMUN = 'P';    // parámetros comunes                             (entre las Pico)
const uint8_t T_ORDEN = 'C';    // ['S' o 'L', ranura]                            (entre las Pico)
const uint8_t T_ESTADO = 'T';   // estado para la pantalla                        (a la RP)
const uint8_t T_AVISO = 'A';    // aviso: [código]                                (a la RP)
const uint8_t T_LATIDO = 'H';   // la RP está viva: [1, teclado girado]            (de la RP a la Pico 1)
const uint8_t T_FUN = 'F';      // tecla con ALT o CTRL para la RP: [tecla, 1/0, bits] (a la RP)
const uint8_t T_GIRO = 'R';     // la RP pide girar o no el teclado: [0/1]       (de la RP a la Pico 1)
const int MAX_DATOS = 16;

// Códigos de aviso: la RP los convierte en zumbador y luces.
enum Aviso : uint8_t {
    AV_PITIDO_CORTO = 1, AV_PITIDO_LARGO = 2,
    AV_VERDE = 10, AV_ROJO = 11, AV_BLANCO = 12, AV_AMARILLO = 13, AV_AZUL = 14, AV_CIAN = 15,
    AV_MENTA = 16, AV_MAGENTA = 17, AV_LIMA = 18, AV_NARANJA = 19, AV_MORADO = 20, AV_ERROR = 21,
    AV_APAGAR = 30                    // ALT + CTRL + UNIFICAR 5 s: la RP pide confirmar el apagado en pantalla
};

struct Enlace {
    Stream *s;
    uint8_t buf[MAX_DATOS + 6];
    int n = 0;
    unsigned long t = 0;
};
Enlace e_rp, e_par;

uint8_t crc8(const uint8_t *p, int n) {
    uint8_t c = 0;
    while (n--) {
        c ^= *p++;
        for (int b = 0; b < 8; b++) c = (c & 0x80) ? (c << 1) ^ 0x07 : (c << 1);
    }
    return c;
}

void enviar_trama(Stream *s, uint8_t dst, uint8_t tipo, const uint8_t *d, uint8_t len) {
    uint8_t t[MAX_DATOS + 6];
    t[0] = SYNC; t[1] = dst; t[2] = ROL_PICO; t[3] = tipo; t[4] = len;
    for (int i = 0; i < len; i++) t[5 + i] = d[i];
    t[5 + len] = crc8(t + 1, 4 + len);
    s->write(t, 6 + len);
}

// Manda hacia la RP: la Pico 1 directo, la Pico 2 por la Pico 1.
void a_rp(uint8_t tipo, const uint8_t *d, uint8_t len) {
#if ROL_PICO == 1
    enviar_trama(&enlace_rp, 0, tipo, d, len);
#else
    enviar_trama(&enlace_par, 0, tipo, d, len);
#endif
}
void a_par(uint8_t tipo, const uint8_t *d, uint8_t len) {
    enviar_trama(&enlace_par, ROL_PICO == 1 ? 2 : 1, tipo, d, len);
}
bool unidas() { return modo_union == LINK_UNIDAS; }

// ---------------------------------------------------------------- avisos (a la RP, sin zumbador ni LED en la Pico)
void aviso(uint8_t codigo) { a_rp(T_AVISO, &codigo, 1); }

// ---------------------------------------------------------------- MIDI
// Si la RP contesta por UART, el MIDI va por UART; si no, por USB (respaldo).
void midi_enviar(int idx, uint8_t st, uint8_t d1, uint8_t d2) {      // idx = número de tecla del panel (255 = sin tecla)
    if (rp_viva) {
        uint8_t d[4] = {(uint8_t)idx, st, d1, d2};
        a_rp(T_NOTA, d, 4);
    } else {
        uint8_t m[3] = {st, d1, d2};
        usb_midi.write(m, 3);
    }
}
void midi_on(int i, int nota, int canal) { midi_enviar(BASE + i, 0x90 | (canal - 1), nota, 127); }
void midi_off(int i, int nota, int canal) { midi_enviar(BASE + i, 0x80 | (canal - 1), nota, 0); }
void midi_sustain(int val, int canal) { midi_enviar(255, 0xB0 | (canal - 1), 64, val); }
void midi_todo_apagado() {
    for (int ch = 0; ch < 16; ch++) midi_enviar(255, 0xB0 | ch, 123, 0);
    for (int i = 0; i < MAX_LOCAL; i++) act_n[i] = 0;
}

// Número de nota de la tecla g (0 a 29). Vertical: se sube por filas de 6 desde abajo a la izquierda. Girado 90º en
// sentido horario: la tecla de abajo a la derecha es la primera y se sube por 6 filas de 5.
int idx_nota(int g) {
    int fila = g / 6, col = g % 6;
    return rot ? (5 - col) * 5 + fila : g;
}

// Orden de la tecla local i dentro del teclado que toca. Unidas: el del panel completo (0 a 29).
// Una Pico sola: cuenta solo sus propias teclas.
int orden_tecla(int i) {
    int n = idx_nota(BASE + i);
    if (unidas()) return n;
    int r = 0;
    for (int j = 0; j < N_LOCAL; j++) if (idx_nota(BASE + j) < n) r++;
    return r;
}

int nota_de_pad(int i) {
    const Escala &sc = SCALES[cm.escala];
    int g = orden_tecla(i);
    int n = 60 + (g / sc.tamano) * 12 + sc.notas[g % sc.tamano] + cm.octava * 12 + cm.transp;
    return max(0, min(127, n));
}

// ---------------------------------------------------------------- sincronía con la otra Pico
void mandar_comunes() {
    if (!unidas()) return;
    uint8_t d[8] = {cm.escala, cm.canal, (uint8_t)cm.octava, (uint8_t)cm.transp, cm.sustain, cm.split, cm.espera_canal, cm.espera_ranura};
    a_par(T_COMUN, d, 8);
}
void aplicar_comunes(const uint8_t *d) {
    cm.escala = d[0] & 15; cm.canal = constrain(d[1], 1, 16);
    cm.octava = constrain((int8_t)d[2], -4, 4); cm.transp = (int8_t)d[3];
    cm.sustain = d[4]; cm.split = d[5] & 3; cm.espera_canal = d[6] ? 1 : 0; cm.espera_ranura = d[7];
    if (cm.sustain) sustain_val = cm.sustain;
    if (cm.espera_canal) espera_canal_ini = millis();
    if (cm.espera_ranura) espera_ranura_ini = millis();
}

void sustain_alternar(int val) {
    sustain_val = val;
    cm.sustain = cm.sustain ? 0 : val;
    midi_sustain(cm.sustain, cm.canal);
    aviso(AV_NARANJA);
    mandar_comunes();
}

// ---------------------------------------------------------------- guardado
uint16_t crc16(const uint8_t *p, size_t n) {
    uint16_t crc = 0xFFFF;
    while (n--) {
        crc ^= (uint16_t)(*p++) << 8;
        for (int b = 0; b < 8; b++) crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : (crc << 1);
    }
    return crc;
}

bool guardar_slot(int slot) {
    if (slot < 0 || slot >= MAX_SLOTS) return false;
    SlotMemoria d;
    memset(&d, 0, sizeof(d));
    d.magic = SLOT_MAGIC;
    d.version = SLOT_VERSION;
    d.escala = cm.escala;
    d.canal = cm.canal;
    d.octava = cm.octava;
    d.transp = cm.transp;
    d.sustain = cm.sustain;
    memcpy(d.acordes, acordes, sizeof(acordes));
    d.crc = crc16((const uint8_t *)&d, sizeof(d) - sizeof(d.crc));
    EEPROM.put(slot * SLOT_SIZE, d);
    return EEPROM.commit();
}

bool cargar_slot(int slot) {
    if (slot < 0 || slot >= MAX_SLOTS) return false;
    SlotMemoria d;
    EEPROM.get(slot * SLOT_SIZE, d);
    if (d.magic != SLOT_MAGIC || d.version != SLOT_VERSION) return false;     // ranura vacía
    if (d.crc != crc16((const uint8_t *)&d, sizeof(d) - sizeof(d.crc))) return false;
    if (d.escala > 15 || d.canal < 1 || d.canal > 16 || d.octava < -4 || d.octava > 4) return false;
    for (int i = 0; i < MAX_LOCAL; i++) {
        if (d.acordes[i].n > MAX_NOTAS) return false;
        for (int k = 0; k < d.acordes[i].n; k++)
            if (d.acordes[i].notas[k] > 127) return false;
    }
    midi_todo_apagado();
    cm.escala = d.escala;
    cm.canal = d.canal;
    cm.octava = d.octava;
    cm.transp = d.transp;
    cm.sustain = d.sustain;
    if (cm.sustain) sustain_val = cm.sustain;
    midi_sustain(cm.sustain, cm.canal);
    memcpy(acordes, d.acordes, sizeof(acordes));
    return true;
}

void borrar_memoria() {
    for (int i = 0; i < MAX_SLOTS * SLOT_SIZE; i++) EEPROM.write(i, 0xFF);
    EEPROM.commit();
}

// SAVE o LOAD de una ranura: con las Pico unidas la otra hace lo mismo con sus acordes.
void orden_ranura(char op, int slot, bool desde_par) {
    bool ok = (op == 'S') ? guardar_slot(slot) : cargar_slot(slot);
    if (ok) aviso(op == 'S' ? AV_MAGENTA : AV_LIMA);
    else aviso(AV_ERROR);
    if (!desde_par && unidas()) {
        uint8_t d[2] = {(uint8_t)op, (uint8_t)slot};
        a_par(T_ORDEN, d, 2);
    }
    if (op == 'L' && ok) mandar_comunes();
}

// ---------------------------------------------------------------- tocar
void tocar_pad(int i) {
    int ch = cm.canal;
    int notas[MAX_NOTAS];
    int n = 0;
    const Acorde &ac = acordes[i];
    int orden = orden_tecla(i);

    if (cm.split > 0) {                           // la mitad grave de un canal, el resto el siguiente
        int bajo = cm.split * 2 - 1;
        ch = (orden < (unidas() ? N_KEYS / 2 : N_LOCAL / 2)) ? bajo : bajo + 1;
        if (ac.n > 0) for (; n < ac.n; n++) notas[n] = ac.notas[n];
        else notas[n++] = nota_de_pad(i);
    } else if (cm.canal == 9) {
        notas[n++] = DRUM_MAP_CH9[orden];
    } else if (cm.canal == 10) {
        notas[n++] = DRUM_MAP_CH10[orden];
    } else if (ac.n > 0) {
        for (; n < ac.n; n++) notas[n] = ac.notas[n];
    } else {
        notas[n++] = nota_de_pad(i);
    }
    act_n[i] = 0;
    act_canal[i] = ch;
    for (int k = 0; k < n; k++) {
        midi_on(i, notas[k], ch);
        act_notas[i][act_n[i]++] = notas[k];
    }
}

void soltar_pad(int i) {
    for (int k = 0; k < act_n[i]; k++) midi_off(i, act_notas[i][k], act_canal[i]);
    act_n[i] = 0;
}

void grabar_pad(int i) {
    if (grabando_pad == -1) {
        grabando_pad = i;
        acordes[i].n = 0;
        aviso(AV_PITIDO_CORTO);
    } else if (acordes[grabando_pad].n < MAX_NOTAS) {
        Acorde &a = acordes[grabando_pad];
        a.notas[a.n++] = nota_de_pad(i);
        aviso(AV_PITIDO_CORTO);
    }
}

// Función de la RP (f1 a f11, pantallas, CONFIG/LIVE, metrónomo visual...): la Pico solo avisa qué tecla y con qué modificador.
void fun_rp(int i, bool abajo, uint8_t bits) {
    uint8_t d[3] = {(uint8_t)(BASE + i), (uint8_t)(abajo ? 1 : 0), bits};
    if (rp_viva) a_rp(T_FUN, d, 3);
    fun_activa[i] = abajo;
}

void girar_teclado(bool valor) {
    rot = valor;
    uint8_t d[2] = {'G', (uint8_t)rot};
    a_par(T_ORDEN, d, 2);
    midi_todo_apagado();
    aviso(AV_CIAN);
}

// Una tecla apretada. Devuelve 1 si fue una tecla de tocar (se avisa a la RP para la miniatura) y 0 si fue una función.
int pad_presionado(int i) {
    int g = BASE + i;
    bool alt = mods & M_ALT, ctrl = mods & M_CTRL;
    if (cm.espera_canal) {                         // ALT + CTRL y luego una tecla 0 a 15: canal 1 a 16
        if (g < 16) { cm.canal = g + 1; aviso(AV_AMARILLO); }
        cm.espera_canal = 0;
        mandar_comunes();
    } else if (cm.espera_ranura) {                 // GUARDAR o CARGAR y luego una tecla 0 a 15: ranura 1 a 16
        char op = (char)cm.espera_ranura;
        cm.espera_ranura = 0;
        mandar_comunes();
        if (g < 16) orden_ranura(op, g, false);
        else aviso(AV_ERROR);
    } else if (alt && ctrl) {
        // las dos juntas solo eligen canal: ninguna tecla hace otra cosa
    } else if (ctrl) {
        if (g <= 10) { fun_rp(i, true, M_CTRL); return 0; }          // segunda capa de f1 a f11
        if (g >= 11 && g <= 26) {                                    // escalas 1 a 16
            cm.escala = g - 11;
            aviso(AV_BLANCO);
            mandar_comunes();
        } else if (g >= 27 && g <= 29) {                             // split 1, 2 y 3
            int sp = g - 26;
            cm.split = (cm.split == sp) ? 0 : sp;
            aviso(AV_MORADO);
            mandar_comunes();
        }
    } else if (alt) {
        aviso(AV_PITIDO_CORTO);
        if (g <= 10 || (g >= 19 && g <= 24) || g == 27) { fun_rp(i, true, M_ALT); return 0; }   // f1-f11, pantallas, navegar, CONFIG/LIVE, metrónomo visual
        switch (g) {
            case 11: cm.octava = max(-4, cm.octava - 1); aviso(AV_AZUL); mandar_comunes(); break;
            case 12: cm.octava = min(4, cm.octava + 1); aviso(AV_CIAN); mandar_comunes(); break;
            case 13: cm.transp--; aviso(AV_MENTA); mandar_comunes(); break;
            case 14: cm.transp++; aviso(AV_MENTA); mandar_comunes(); break;
            case 15: sustain_alternar(70); break;
            case 16: sustain_alternar(127); break;
            case 17: midi_todo_apagado(); aviso(AV_ROJO); aviso(AV_PITIDO_LARGO); break;
            case 18: grabando = !grabando; grabando_pad = -1; break;
            case 25: cm.espera_ranura = 'S'; espera_ranura_ini = millis(); aviso(AV_MAGENTA); mandar_comunes(); break;
            case 26: cm.espera_ranura = 'L'; espera_ranura_ini = millis(); aviso(AV_LIMA); mandar_comunes(); break;
            case 28: girar_teclado(!rot); break;
            case 29: espera_i = i; espera_ini = millis(); espera_hecho = false; reinicio_ajustes_hecho = false; break;   // se mantiene 3 s o 15 s
        }
    } else {
        if (grabando) grabar_pad(i); else tocar_pad(i);
        return 1;
    }
    return 0;
}

// ---------------------------------------------------------------- reinicios (ALT + tecla 29 mantenida)
void reiniciar_ajustes() {
    bool giro = rot;
    cm = Comunes();
    rot = giro;
    sustain_val = 127;
    grabando = false; grabando_pad = -1;
    midi_sustain(0, cm.canal);
    mandar_comunes();
}

void borrar_todo() {
    borrar_memoria();
    memset(acordes, 0, sizeof(acordes));
    reiniciar_ajustes();
    midi_todo_apagado();
}

void revisar_reinicio(unsigned long now) {
    if (espera_i < 0) return;
    if (!(mods & M_ALT) || !pad_estable[espera_i]) { espera_i = -1; return; }
    unsigned long t = now - espera_ini;
    if (t >= 3000 && t < 15000 && !espera_hecho && !reinicio_ajustes_hecho) {   // 3 s: ajustes de tocar a su valor inicial
        reinicio_ajustes_hecho = true;
        reiniciar_ajustes();
        uint8_t d[2] = {'r', 0};
        a_par(T_ORDEN, d, 2);
        aviso(AV_AMARILLO);
        aviso(AV_PITIDO_CORTO);
    } else if (t >= 15000 && !espera_hecho) {               // 15 s: borra las 16 ranuras y todo vuelve de fábrica
        espera_hecho = true;
        borrar_todo();
        uint8_t d[2] = {'B', 0};
        a_par(T_ORDEN, d, 2);
        aviso(AV_ROJO);
        aviso(AV_PITIDO_LARGO);
    }
}

// ---------------------------------------------------------------- recepción de tramas
void atender(uint8_t dst, uint8_t org, uint8_t tipo, const uint8_t *d, uint8_t len) {
    switch (tipo) {
        case T_MODS:                                   // llega a la Pico 2
            if (len >= 3) {
                mods = d[0];
                modo_union = d[1];
                rp_viva = d[2];
                rp_viva_t = millis();
            }
            break;
        case T_COMUN: if (len >= 8 && unidas()) aplicar_comunes(d); break;
        case T_ORDEN:
            if (len >= 2) {
                if (d[0] == 'S' || d[0] == 'L') orden_ranura((char)d[0], d[1], true);
                else if (d[0] == 'r') reiniciar_ajustes();
                else if (d[0] == 'B') borrar_todo();
                else if (d[0] == 'G') { rot = d[1] ? true : false; midi_todo_apagado(); }
            }
            break;
        case T_LATIDO:                                 // llega a la Pico 1
            if (!rp_viva && len >= 2) {                // la RP acaba de aparecer: manda cómo se guardó el giro del teclado
                rot = d[1] ? true : false;
                uint8_t g[2] = {'G', (uint8_t)rot};
                a_par(T_ORDEN, g, 2);
            }
            rp_viva = true; rp_viva_t = millis();
            break;
        case T_GIRO:                                   // la web de la RP cambió el giro
            if (len >= 1) { rot = d[0] ? true : false; uint8_t g[2] = {'G', (uint8_t)rot}; a_par(T_ORDEN, g, 2); midi_todo_apagado(); }
            break;
    }
}

void procesar(Enlace &e, Enlace *reenvio_rp, Enlace *reenvio_par) {
    while (e.s->available()) {
        uint8_t b = e.s->read();
        if (e.n == 0 && b != SYNC) continue;
        if (e.n && millis() - e.t > 50) { e.n = 0; if (b != SYNC) continue; }   // trama a medias: se descarta
        e.buf[e.n++] = b;
        e.t = millis();
        if (e.n >= 5) {
            uint8_t len = e.buf[4];
            if (len > MAX_DATOS) { e.n = 0; continue; }
            if (e.n == 6 + len) {
                if (crc8(e.buf + 1, 4 + len) == e.buf[5 + len]) {
                    uint8_t dst = e.buf[1];
                    if (dst == ROL_PICO) atender(dst, e.buf[2], e.buf[3], e.buf + 5, len);
#if ROL_PICO == 1
                    else if (dst == 0 && reenvio_rp) reenvio_rp->s->write(e.buf, e.n);       // de la Pico 2 hacia la RP
                    else if (dst == 2 && reenvio_par) reenvio_par->s->write(e.buf, e.n);     // de la RP hacia la Pico 2
#endif
                }
                e.n = 0;
            }
        }
    }
}

// ---------------------------------------------------------------- arranque
void setup() {
    TinyUSBDevice.setProductDescriptor(NOMBRE_DISPOSITIVO);
    usb_midi.setStringDescriptor(NOMBRE_DISPOSITIVO);
    usb_midi.begin();
    EEPROM.begin(4096);

#if ROL_PICO == 1
    pinMode(PIN_ALT, INPUT_PULLUP);
    pinMode(PIN_CTRL, INPUT_PULLUP);
    pinMode(PIN_UNIFICAR, INPUT_PULLUP);
    enlace_rp.begin(BAUDIOS);
    e_rp.s = &enlace_rp;
#endif
    enlace_par.begin(BAUDIOS);
    e_par.s = &enlace_par;

    for (int i = 0; i < N_LOCAL; i++) {
        pinMode(i, INPUT_PULLUP);
        pad_estable[i] = false;
        pad_raw[i] = true;
        pad_t[i] = 0;
        fun_activa[i] = false;
    }
    memset(acordes, 0, sizeof(acordes));
}

// Botones de la Pico 1 con antirrebote de 20 ms: ALT, CTRL y UNIFICAR.
#if ROL_PICO == 1
struct Boton { int pin; unsigned long t; bool raw; bool estable; };
Boton botones[3] = {{PIN_ALT, 0, false, false}, {PIN_CTRL, 0, false, false}, {PIN_UNIFICAR, 0, false, false}};

uint8_t leer_modificadores(unsigned long now, bool &unificar_toque, bool &unificar_abajo) {
    uint8_t bits = 0;
    unificar_toque = false;
    for (int k = 0; k < 3; k++) {
        Boton &b = botones[k];
        bool v = !digitalRead(b.pin);
        if (v != b.raw) { b.raw = v; b.t = now; }
        if ((now - b.t) > 20 && b.raw != b.estable) {
            b.estable = b.raw;
            if (k == 2 && b.estable) unificar_toque = true;
        }
        if (k < 2 && b.estable) bits |= (1 << k);
    }
    unificar_abajo = botones[2].estable;
    return bits;
}
#endif

unsigned long ultimo_estado = 0, ultimo_mods = 0;

void enviar_estado() {
    uint8_t d[11] = {ROL_PICO, mods, (uint8_t)((grabando ? 1 : 0) | (cm.espera_canal ? 2 : 0) | (cm.sustain ? 4 : 0) | (rp_viva ? 8 : 0)),
                     cm.escala, cm.canal, (uint8_t)(cm.octava + 8), (uint8_t)(cm.transp + 64), cm.split, modo_union,
                     (uint8_t)(grabando_pad + 1), (uint8_t)(rot ? 1 : 0)};
    a_rp(T_ESTADO, d, 11);
}

void loop() {
    unsigned long now = millis();

#if ROL_PICO == 1
    procesar(e_rp, &e_rp, &e_par);
    procesar(e_par, &e_rp, &e_par);
    bool toque, unif_abajo;
    uint8_t leidos = leer_modificadores(now, toque, unif_abajo);
    bool juntas = (leidos & (M_ALT | M_CTRL)) == (M_ALT | M_CTRL);
    if (toque && !juntas) {                        // UNIFICAR: solo Pico 1 -> solo Pico 2 -> unidas
        modo_union = (modo_union == LINK_UNIDAS) ? LINK_SOLO1 : (modo_union == LINK_SOLO1 ? LINK_SOLO2 : LINK_UNIDAS);
        aviso(AV_PITIDO_CORTO);
        enviar_estado();
    }
    // Apagado seguro: ALT + CTRL + UNIFICAR sostenidos 5 s; la confirmación se hace en la pantalla de la RP.
    static unsigned long apagado_ini = 0;
    if (juntas && unif_abajo) {
        if (apagado_ini == 0) {
            apagado_ini = now;
            if (cm.espera_canal) { cm.espera_canal = 0; mandar_comunes(); }
        }
        if (!apagado_enviado && now - apagado_ini >= APAGADO_MS) {
            apagado_enviado = true;
            aviso(AV_APAGAR);
        }
    } else {
        apagado_ini = 0;
        apagado_enviado = false;
    }
    // Los modificadores solo llegan a la Pico a la que le toca ("solo Pico 1", "solo Pico 2" o las dos).
    uint8_t mods_antes_rp = mods;
    mods = (modo_union == LINK_SOLO2) ? 0 : leidos;
    uint8_t para_pico2 = (modo_union == LINK_SOLO1) ? 0 : leidos;
    if (mods != mods_antes_rp) enviar_estado();       // la RP se entera enseguida de ALT y CTRL
    if (now - ultimo_mods > 100 || para_pico2 != mods_prev) {
        uint8_t d[3] = {para_pico2, modo_union, rp_viva};
        a_par(T_MODS, d, 3);
        mods_prev = para_pico2;
        ultimo_mods = now;
    }
    if (rp_viva && now - rp_viva_t > 3000) rp_viva = false;
#else
    procesar(e_par, nullptr, nullptr);
    if (now - rp_viva_t > 1000) { mods = 0; }        // sin noticias de la Pico 1: nada de modificadores pegados
    if (now - rp_viva_t > 3000) rp_viva = false;
#endif

    // ALT + CTRL (con la Pico a la que le toque): la siguiente tecla elige el canal. Cuenta cuando el segundo
    // botón se aprieta con el primero ya sostenido, en cualquier orden.
    static uint8_t mods_antes = 0;
    if (((mods & (M_ALT | M_CTRL)) == (M_ALT | M_CTRL)) && ((mods_antes & (M_ALT | M_CTRL)) != (M_ALT | M_CTRL))) {
        cm.espera_canal = !cm.espera_canal;
        espera_canal_ini = now;
        aviso(AV_PITIDO_CORTO);
        mandar_comunes();
    }
    mods_antes = mods;
    if (cm.espera_canal && (now - espera_canal_ini) > ESPERA_CANAL_MS) { cm.espera_canal = 0; mandar_comunes(); }
    if (cm.espera_ranura && (now - espera_ranura_ini) > ESPERA_CANAL_MS) { cm.espera_ranura = 0; mandar_comunes(); }

    revisar_reinicio(now);

    for (int i = 0; i < N_LOCAL; i++) {
        bool raw = digitalRead(i);
        if (raw != pad_raw[i]) {
            pad_raw[i] = raw;
            pad_t[i] = now;
        }
        if ((now - pad_t[i]) > DEBOUNCE_MS) {
            bool presionado = !raw;
            if (presionado != pad_estable[i]) {
                pad_estable[i] = presionado;
                if (presionado) {
                    if (pad_presionado(i) == 1) {
                        uint8_t d[2] = {(uint8_t)(BASE + i), 1};
                        if (rp_viva) a_rp(T_PAD, d, 2);
                    }
                } else {
                    soltar_pad(i);                // siempre suelta con el canal con que sonó
                    uint8_t d[2] = {(uint8_t)(BASE + i), 0};
                    if (rp_viva) a_rp(T_PAD, d, 2);
                    if (fun_activa[i]) fun_rp(i, false, 0);
                }
            }
        }
    }

    if (now - ultimo_estado > 1000) { enviar_estado(); ultimo_estado = now; }
}
