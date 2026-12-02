# =============================================================================
#  BLE-BMS -> UART ko'prigi (ESP32 + MicroPython)
#  Batareya: LK8625 / LR381V10 (BLE, "3A 7E" protokoli)
# =============================================================================
#
# NIMA QILADI
#   ESP32 batareyaning BMS'iga Bluetooth (BLE) orqali ulanadi, undan kuchlanish,
#   zaryad, harorat va yacheyka kuchlanishlarini so'raydi va ularni monitorga
#   UART orqali yuboradi. Monitor shu ma'lumotni batareya holati sifatida
#   ko'rsatadi.
#
# NEGA KERAK (qisqa tarix, to'liqrog'i README.md da)
#   Avval tizimda JBD turidagi BMS bor edi. Monitor JBD tilida gaplashadi, eski
#   kod esa BMS javobini monitorga XOM holda uzatardi, hech narsani
#   o'zgartirmasdan. Keyin batareya almashtirildi. Yangi batareya JBD emas,
#   o'zining BLE protokolida ("3A 7E") gaplashadi, xom uzatish endi
#   ishlamaydi: monitor tushunmaydigan baytlar oladi.
#   Monitorni o'zgartirmaslik uchun ESP32 endi ma'lumotni OLADI, tarjima qiladi
#   va monitor tushunadigan JBD "basic info" freymi (DD 03 ... 77) ko'rinishida
#   YUBORADI. Shuning uchun fayl ichida JBD qismi (build_jbd_*) saqlangan.
#   Freym tuzilishi eski BMS'ning logik analizator yozuvidan olingan:
#   9600 baud, sekundiga 1 freym, LEN = 0x28, 3 ta harorat, 11 baytli qo'shimcha qism.
#
# MA'LUMOT OQIMI
#
#   Batareya (BLE ffe1/ffe2)  -->  ESP32  -->  Monitor RX
#        "3A 7E" protokoli        so'raydi,      JBD freymi
#                                 o'qiydi,       (DD 03 ... 77)
#                                 tarjima qiladi
#
# ULASH (eski kod bilan bir xil)
#   ESP32 GND            -> Monitor GND
#   ESP32 TX (GPIO4)     -> Monitor RX kirishi
#   Baudrate 9600 (eski kodda ham shunday edi; monitor boshqacha bo'lsa o'zgartiring).
#
# BLE TOMONI (haqiqiy batareyada tekshirilgan)
#   So'rov : 3A 7E 01 01 <CMD> 00 <CHK>        CHK = oldingi baytlar yig'indisi & 0xFF
#   Javob  : 3B 7E 01 01 <CMD> <LEN> <DATA> <CHK>
#   CMD 0x1E = asosiy ma'lumot, 0x1F = harorat, 0x20 = yacheykalar.
#
# TEKSHIRILMAGAN (batareya yozish paytida 0 A da turgan, mini-dastur bilan solishtirilmagan)
#   - tok birligi va ishorasi      -> CURRENT_FACTOR, CURRENT_SIGN
#   - FET holati, himoya bayroqlari, sikllar soni: o'zgarmas qiymat (3 / 0 / 0).
#     Monitor faqat kuchlanish va foizni ko'rsatadi, shuning uchun ahamiyatsiz.
#
# TEKSHIRILGAN
#   Zaryad foizi = xom maydon / 50. Mini-dastur bilan solishtirildi:
#   xom 4375 -> 87.5 %, mini-dastur ham 87.5 % ko'rsatdi.
#   Monitorga butun son ketadi (eng yaqin butunga yaxlitlangan).
#
# MUHIM
#   Batareya bir vaqtda faqat BITTA qurilma bilan gaplashadi. Telefondagi
#   mini-dastur ulangan bo'lsa, ESP32 ulana olmaydi. ESP32 batareyaga yaqin
#   turishi kerak (BLE masofasi qisqa).

import bluetooth                       # MicroPython BLE moduli
import time
from micropython import const          # const(): qiymat kompilyatsiya vaqtida joylanadi (xotira tejaydi)
from machine import UART, Pin

# ----------------- SOZLAMALAR -----------------
# Faqat shu blokni o'zgartirsangiz yetarli.

# Batareyaning Bluetooth manzili (MAC). Batareyadagi stikerda yoki BLE skaner
# ilovasida (masalan, nRF Connect) "LK8625" nomli qurilma sifatida ko'rinadi.
# Bu yerda namuna turibdi, o'zingiznikini yozing.
TARGET_ADDR = "AA:BB:CC:DD:EE:FF"
UART_ID = 1                 # ESP32 ning 1-UART'i (0-UART konsol/REPL uchun band)
UART_TX_PIN = 4             # monitorning RX kirishiga ketadigan pin (GPIO4)
UART_BAUDRATE = 9600        # monitor kutgan tezlik

POLL_INTERVAL_MS = 1000     # monitorga qancha tez yangilanish yuborilsin (eski kod: 1 s)
STALE_MS = 5000             # shuncha vaqt yangi ma'lumot kelmasa, UART ga yuborishni to'xtatadi
                            # (eskirgan raqamni monitorga yuborib qo'ymaslik uchun)
HELLO_EVERY_MS = 10000      # mini-dastur kabi vaqti-vaqti bilan 0x50 ("salom") yuboriladi

NOMINAL_AH = 50.0           # xom maydon shkalasi (5000 = 100 %); mini-dastur bilan tasdiqlangan
CURRENT_FACTOR = 1.0        # JBD birligi (10 mA) / batareyaning xom birligi - TEKSHIRILMAGAN
CURRENT_SIGN = 1            # JBD: zaryad = +, razryad = -. Teskari chiqsa -1 qiling
FET_STATUS = 3              # bit0 = zaryad FET, bit1 = razryad FET (ikkalasi yoniq)
MAX_NTC = 3                 # JBD freymiga ko'pi bilan shuncha harorat sensori qo'shiladi
JBD_VERSION = 0x8B          # eski BMS freymidagi versiya baytiga mos
PRODUCTION_DATE = 0         # JBD sana maydoni (ahamiyatsiz)
EXT_TAIL = b"\x00\x13\x00\x00"   # eski BMS freymining oxirgi 4 qo'shimcha bayti (aynan nusxa)
SEND_CELL_FRAME = False     # True: har safar DD 04 (yacheyka kuchlanishlari) ham yuboriladi
VERBOSE = True              # True: har freymni konsolga (Thonny) ham chiqaradi
# ------------------------------------------------

# MicroPython bluetooth moduli hodisalarining raqamlari (_irq funksiyasiga
# "event" sifatida keladi). Faqat shu kodda kerak bo'lganlari yozilgan.
_IRQ_PERIPHERAL_CONNECT = const(7)             # batareyaga ulandik
_IRQ_PERIPHERAL_DISCONNECT = const(8)          # aloqa uzildi
_IRQ_GATTC_SERVICE_RESULT = const(9)           # xizmat topildi
_IRQ_GATTC_SERVICE_DONE = const(10)            # xizmat qidirish tugadi
_IRQ_GATTC_CHARACTERISTIC_RESULT = const(11)   # xarakteristika topildi
_IRQ_GATTC_CHARACTERISTIC_DONE = const(12)     # xarakteristika qidirish tugadi
_IRQ_GATTC_DESCRIPTOR_RESULT = const(13)       # deskriptor topildi
_IRQ_GATTC_DESCRIPTOR_DONE = const(14)         # deskriptor qidirish tugadi
_IRQ_GATTC_WRITE_DONE = const(17)              # yozish tasdiqlandi
_IRQ_GATTC_NOTIFY = const(18)                  # batareya xabar yubordi (notify)

# Batareyaning BLE xizmati: bitta xizmat (ffe0), ichida ikkita kanal.
SVC_UUID = bluetooth.UUID("00010203-0405-0607-0809-0a0b0c0dffe0")
RX_UUID = bluetooth.UUID("00010203-0405-0607-0809-0a0b0c0dffe1")   # batareya -> ESP32 (notify)
TX_UUID = bluetooth.UUID("00010203-0405-0607-0809-0a0b0c0dffe2")   # ESP32 -> batareya (write)
CCCD_UUID = bluetooth.UUID(0x2902)   # "notify'ni yoq" deb yoziladigan standart deskriptor

# Batareya buyruqlari ("3A 7E" protokolidagi <CMD> bayti)
CMD_HELLO = const(0x50)   # "salom": mini-dastur ham shuni yuboradi
CMD_MAIN = const(0x1E)    # asosiy: kuchlanish, tok, qoldiq sig'im
CMD_TEMPS = const(0x1F)   # haroratlar
CMD_CELLS = const(0x20)   # yacheykalar kuchlanishi va balans holati


def hexs(data, sep=" "):
    # Baytlarni o'qish uchun "DD 03 00 ..." ko'rinishiga o'tkazadi (konsol uchun).
    return sep.join("%02X" % b for b in data)


def str_to_addr(s):
    # "AA:BB:CC:..." matnini 6 baytli manzilga o'tkazadi (gap_connect shuni kutadi).
    return bytes(int(x, 16) for x in s.split(":"))


# ---------------- batareya protokoli (3A 7E) ----------------
def make_request(cmd):
    # So'rov: 3A 7E 01 01 <CMD> 00 <CHK>. Oxirgi bayt (CHK) oldingi 6 baytning
    # yig'indisi, past 8 bit.
    b = bytes([0x3A, 0x7E, 0x01, 0x01, cmd, 0x00])
    return b + bytes([sum(b) & 0xFF])


class Parser:
    """Notify bo'laklaridan to'liq javob freymlarini yig'adi."""

    # BLE bitta javobni bir necha bo'lakka bo'lib yuborishi mumkin. Parser
    # bo'laklarni buferga qo'shib boradi va faqat to'liq, CHK to'g'ri freymlarni
    # qaytaradi. Javob formati: 3B 7E 01 01 <CMD> <LEN> <DATA...> <CHK>
    # (shuning uchun jami uzunlik = 7 + LEN).

    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf = self.buf + data
        out = []
        while True:
            # Javob boshi "3B 7E" ni qidiramiz; undan oldingi axlat tashlanadi.
            i = self.buf.find(b"\x3B\x7E")
            if i < 0:
                # Boshi topilmadi. Agar oxirgi bayt 0x3B bo'lsa, "7E" keyingi
                # bo'lakda kelishi mumkin, shuning uchun uni saqlab qolamiz.
                if len(self.buf) > 0 and self.buf[-1] == 0x3B:
                    self.buf = self.buf[-1:]
                else:
                    self.buf = b""
                break
            if i > 0:
                self.buf = self.buf[i:]
            if len(self.buf) < 6:
                break                          # LEN baytigacha hali yetib kelmagan
            total = 7 + self.buf[5]
            if len(self.buf) < total:
                break                          # freym hali to'liq emas, keyingi bo'lakni kutamiz
            frame = self.buf[:total]
            self.buf = self.buf[total:]
            if (sum(frame[:-1]) & 0xFF) != frame[-1]:
                continue                      # CHK xato - tashlab yuboramiz
            out.append((frame[4], frame[6:-1]))   # (buyruq, ma'lumot qismi)
        return out


# Kichik yordamchilar: batareya javobidagi sonlar "little-endian" (past bayt
# avval) tartibida keladi.
def u16(d, o):
    return d[o] | (d[o + 1] << 8)


def i16(d, o):
    # Ishorali 16 bitli son (tok manfiy bo'lishi mumkin).
    v = u16(d, o)
    return v - 65536 if v >= 32768 else v


def decode(cmd, d, st):
    """Bitta javobni st (lug'at) ga yozadi."""
    # st - batareyaning oxirgi ma'lum holati. Har buyruq javobi o'z maydonlarini
    # yangilaydi, qolganlari o'zgarmaydi.
    if cmd == CMD_MAIN and len(d) >= 26:
        st["v10"] = u16(d, 0)              # umumiy kuchlanish, 10 mV (66.72 V -> 6672)
        st["i_raw"] = i16(d, 2)            # tok, xom birlik
        st["resid"] = u16(d, 4)            # qoldiq sig'im (ehtimol 10 mAh) - tekshirilmagan
    elif cmd == CMD_TEMPS and len(d) >= 2:
        n = u16(d, 0)                      # sensorlar soni
        st["temps"] = [u16(d, 2 + 2 * k) for k in range(n) if 4 + 2 * k <= len(d)]  # 0.1 K
    elif cmd == CMD_CELLS and len(d) >= 5:
        n = u16(d, 0)                      # yacheykalar soni
        st["bal"] = d[2] | (d[3] << 8) | (d[4] << 16)   # balans bitlari (har yacheyka uchun 1 bit)
        st["cells"] = [u16(d, 5 + 2 * k) for k in range(n) if 7 + 2 * k <= len(d)]  # mV


# ---------------- JBD freymlari (monitor uchun) ----------------
# Bu qism monitor bilan gaplashadi. Monitor JBD tilini biladi, shuning uchun
# batareyadan olingan ma'lumot shu formatga o'tkaziladi (tarixi README.md da).
def be16(v):
    # JBD sonlari "big-endian" (yuqori bayt avval), batareyadan kelganidan teskari.
    v = int(v) & 0xFFFF
    return bytes([v >> 8, v & 0xFF])


def jbd_frame(cmd, data):
    # JBD javob freymi: DD <cmd> 00 <uzunlik> <ma'lumot> <chk16> 77
    #   DD / 77 = boshi va oxiri belgisi, 00 = "xato yo'q" holati.
    #   chk16 = 0x10000 - (holat + uzunlik + ma'lumot yig'indisi), 16 bit.
    body = bytes([0x00, len(data)]) + data
    chk = (0x10000 - sum(body)) & 0xFFFF
    return bytes([0xDD, cmd]) + body + be16(chk) + bytes([0x77])


def build_jbd_basic(st):
    """JBD 0x03 javobi: DD 03 00 <len> <ma'lumot> <chk16> 77"""
    # Ma'lumot qismi tartibi (har biri 2 bayt, aksi aytilmasa):
    #    0  umumiy kuchlanish (10 mV)       12-15 balans holati (2 ta so'z)
    #    2  tok (10 mA, ishorali)           16    himoya bayroqlari
    #    4  qoldiq sig'im (10 mAh)          18    versiya (1 bayt)
    #    6  nominal sig'im (10 mAh)         19    zaryad foizi (1 bayt)
    #    8  sikllar soni                    20    FET holati (1 bayt)
    #   10  ishlab chiqarilgan sana         21    yacheykalar soni (1 bayt)
    #                                       22    harorat sensorlari soni (1 bayt)
    #   23+ har sensor uchun harorat (0.1 K), keyin 11 baytli qo'shimcha qism
    cells = st.get("cells") or []
    temps = (st.get("temps") or [])[:MAX_NTC]
    resid = st.get("resid", 0)
    nominal = int(NOMINAL_AH * 100)                  # 10 mAh birlikda
    # Zaryad foizi = qoldiq / nominal, eng yaqin butunga yaxlitlangan, 100 dan oshmaydi.
    soc = 0
    if nominal > 0:
        soc = (resid * 100 + nominal // 2) // nominal
    if soc > 100:
        soc = 100
    cur = int(st.get("i_raw", 0) * CURRENT_FACTOR) * CURRENT_SIGN
    bal = st.get("bal", 0)
    d = (be16(st.get("v10", 0)) + be16(cur) + be16(resid) + be16(nominal) +
         be16(0) +                                   # sikllar soni (noma'lum)
         be16(PRODUCTION_DATE) +                     # ishlab chiqarilgan sana
         be16(bal & 0xFFFF) + be16((bal >> 16) & 0xFFFF) +
         be16(0) +                                   # himoya bayroqlari (noma'lum)
         bytes([JBD_VERSION, soc, FET_STATUS, len(cells), len(temps)]))
    for t in temps:
        d = d + be16(t)
    # Eski BMS freymida haroratlardan keyin yana 11 bayt bor edi (LEN = 0x28):
    # 00 00 00 | nominal | qoldiq | 00 13 00 00. Monitor aynan shu uzunlikni kutishi
    # mumkin, shuning uchun xuddi shunday qo'shamiz.
    d = d + b"\x00\x00\x00" + be16(nominal) + be16(resid) + EXT_TAIL
    return jbd_frame(0x03, d)


def build_jbd_cells(st):
    """JBD 0x04 javobi: har yacheyka uchun u16 (mV)."""
    # Faqat SEND_CELL_FRAME = True bo'lsa yuboriladi.
    d = b""
    for c in st.get("cells") or []:
        d = d + be16(c)
    return jbd_frame(0x04, d)


# ---------------- BLE ko'prik ----------------
class Bridge:
    # Ishlash tartibi (run -> session -> connect_and_discover):
    #   1. Batareyaga ulanish, xizmat/xarakteristikalarni topish, notify'ni yoqish.
    #   2. Har POLL_INTERVAL_MS da uchta buyruq (asosiy, harorat, yacheyka) so'rash.
    #   3. Javoblardan JBD freymi yasab, UART orqali monitorga yuborish.
    #   4. Aloqa uzilsa yoki xato bo'lsa: tozalab, 2 soniyadan keyin qaytadan.
    # Hamma BLE ishlari asinxron: _irq hodisalarni belgi (flag) qilib qo'yadi,
    # wait() esa belgi o'zgarguncha kutadi.

    def __init__(self):
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        self.ble.irq(self._irq)
        self.uart = UART(UART_ID, baudrate=UART_BAUDRATE, tx=Pin(UART_TX_PIN))
        self.addr = str_to_addr(TARGET_ADDR)
        self.t0 = time.ticks_ms()
        print("UART tayyor: TX=GPIO%d, baudrate=%d" % (UART_TX_PIN, UART_BAUDRATE))
        self._reset()

    def _reset(self):
        # Har yangi ulanish urinishidan oldin hamma holatni tozalaydi.
        self.conn = None             # ulanish raqami (handle)
        self.connected = False
        self.svc = None              # ffe0 xizmatining (boshi, oxiri) handle'lari
        self.svc_done = False
        self.rx_val = None           # batareya -> ESP32 kanali (ffe1) handle'i
        self.tx_val = None           # ESP32 -> batareya kanali (ffe2) handle'i
        self.char_done = False
        self.cccds = []              # topilgan CCCD deskriptor handle'lari
        self.desc_done = False
        self.write_done = False
        self.write_status = None
        self.rx_chunks = []          # kelgan notify bo'laklari (IRQ qo'yadi, process_rx oladi)
        self.parser = Parser()
        self.st = {}                 # batareyaning oxirgi ma'lum holati
        self.got = set()             # qaysi buyruqlarga javob kelgani
        self.t_ok = None             # oxirgi muvaffaqiyatli CMD_MAIN javobi vaqti

    def _t(self):
        # Dastur boshlanganidan beri o'tgan millisekund (konsol yozuvlari uchun).
        return time.ticks_diff(time.ticks_ms(), self.t0)

    # IRQ ichida faqat yengil ishlar
    def _irq(self, event, data):
        # Bluetooth hodisalari shu yerga keladi. Bu funksiya uzilish ichida
        # ishlaydi, shuning uchun og'ir ish (print, kutish, UART yozish) qilinmaydi,
        # faqat belgilar qo'yiladi va ma'lumot yig'iladi.
        if event == _IRQ_PERIPHERAL_CONNECT:
            conn_handle, addr_type, addr = data
            self.conn = conn_handle
            self.connected = True
        elif event == _IRQ_PERIPHERAL_DISCONNECT:
            self.connected = False
        elif event == _IRQ_GATTC_SERVICE_RESULT:
            conn_handle, start_handle, end_handle, uuid = data
            if uuid == SVC_UUID:
                self.svc = (start_handle, end_handle)
        elif event == _IRQ_GATTC_SERVICE_DONE:
            self.svc_done = True
        elif event == _IRQ_GATTC_CHARACTERISTIC_RESULT:
            conn_handle, end_handle, value_handle, properties, uuid = data
            if uuid == RX_UUID:
                self.rx_val = value_handle
            elif uuid == TX_UUID:
                self.tx_val = value_handle
        elif event == _IRQ_GATTC_CHARACTERISTIC_DONE:
            self.char_done = True
        elif event == _IRQ_GATTC_DESCRIPTOR_RESULT:
            conn_handle, dsc_handle, uuid = data
            if uuid == CCCD_UUID:
                self.cccds.append(dsc_handle)
        elif event == _IRQ_GATTC_DESCRIPTOR_DONE:
            self.desc_done = True
        elif event == _IRQ_GATTC_WRITE_DONE:
            conn_handle, value_handle, status = data
            self.write_status = status
            self.write_done = True
        elif event == _IRQ_GATTC_NOTIFY:
            conn_handle, value_handle, notify_data = data
            self.rx_chunks.append(bytes(notify_data))

    def process_rx(self):
        # IRQ yig'gan notify bo'laklarini parserga beradi va to'liq javoblarni
        # st holatiga yozadi. Asosiy oqimda chaqiriladi (IRQ ichida emas).
        while self.rx_chunks:
            raw = self.rx_chunks.pop(0)
            for cmd, d in self.parser.feed(raw):
                decode(cmd, d, self.st)
                self.got.add(cmd)
                if cmd == CMD_MAIN:
                    self.t_ok = time.ticks_ms()

    def wait(self, cond, ms, need_conn=True):
        # cond() rost bo'lguncha, ko'pi bilan ms millisekund kutadi. Kutish paytida
        # kelgan javoblarni qayta ishlaydi. Qaytaradi: True = shart bajarildi,
        # False = vaqt tugadi yoki (need_conn bo'lsa) aloqa uzildi.
        t0 = time.ticks_ms()
        while True:
            self.process_rx()
            if cond():
                return True
            if need_conn and not self.connected:
                return False
            if time.ticks_diff(time.ticks_ms(), t0) > ms:
                return False
            time.sleep_ms(10)

    def cleanup(self):
        # Qayta urinishdan oldin eski ulanishni to'liq yopadi, aks holda
        # batareya "band" bo'lib qolishi mumkin.
        try:
            self.ble.gap_connect(None)           # kutilayotgan ulanish urinishini bekor qiladi
        except Exception:
            pass
        if self.connected and self.conn is not None:
            try:
                self.ble.gap_disconnect(self.conn)
            except Exception:
                pass
            self.wait(lambda: not self.connected, 3000, need_conn=False)
        time.sleep_ms(500)

    def send(self, cmd):
        self.ble.gattc_write(self.conn, self.tx_val, make_request(cmd), 0)   # 0 = javobsiz

    def connect_and_discover(self):
        # Ulanish ketma-ketligi: ulan -> xizmat -> xarakteristikalar -> deskriptorlar
        # -> notify'ni yoq. Har qadam muvaffaqiyatsiz bo'lsa, sababini yozib False qaytaradi.
        self._reset()
        print("[%6d ms] Batareyaga ulanilmoqda: %s" % (self._t(), TARGET_ADDR))
        self.ble.gap_connect(0, self.addr, 6000)
        if not self.wait(lambda: self.connected, 8000, need_conn=False):
            print("Ulanib bo'lmadi (batareya yaqinmi? telefon ulanib turmaganmi?).")
            return False
        time.sleep_ms(300)
        self.ble.gattc_discover_services(self.conn)
        if not self.wait(lambda: self.svc_done, 5000) or self.svc is None:
            print("ffe0 xizmati topilmadi.")
            return False
        self.ble.gattc_discover_characteristics(self.conn, self.svc[0], self.svc[1])
        if not self.wait(lambda: self.char_done, 5000) or self.rx_val is None or self.tx_val is None:
            print("ffe1/ffe2 topilmadi.")
            return False
        # Kutubxona boshlang'ich handle ni natijaga kiritmaydi (haqiqiy batareyada tekshirildi:
        # rx_val+1 dan qidirilsa CCCD chiqib ketadi), shuning uchun butun xizmat bo'yicha qidiramiz.
        self.ble.gattc_discover_descriptors(self.conn, self.svc[0], self.svc[1])
        if not self.wait(lambda: self.desc_done, 5000):
            print("Deskriptorlarni qidirish tugamadi (aloqa uzildi yoki vaqt tugadi).")
            return False
        # Notify'ni yoqadigan CCCD: ffe1 dan keyingi eng yaqin deskriptor.
        after = [h for h in self.cccds if h > self.rx_val]
        if after:
            cccd = min(after)
        else:
            cccd = self.rx_val + 1
            print("CCCD ro'yxatda yo'q, taxminiy handle: %d" % cccd)
        self.ble.gattc_write(self.conn, cccd, b"\x01\x00", 1)   # 01 00 = "notify yoq"
        if not self.wait(lambda: self.write_done, 5000) or self.write_status != 0:
            print("Notify yoqib bo'lmadi (status=%s)." % self.write_status)
            return False
        print("[%6d ms] Ulandi, notify yoqildi. Ko'prik ishlayapti." % self._t())
        return True

    def poll_once(self):
        # Uchta buyruqni ketma-ket so'raydi, har biriga javobni 0.7 s gacha kutadi.
        for cmd in (CMD_MAIN, CMD_TEMPS, CMD_CELLS):
            if not self.connected:
                return
            self.got.discard(cmd)
            self.send(cmd)
            self.wait(lambda: cmd in self.got, 700)

    def emit(self):
        # Monitorga bitta JBD freymini yuboradi. Agar so'nggi CMD_MAIN javobi
        # STALE_MS dan eski bo'lsa, eskirgan ma'lumot yuborilmaydi.
        now = time.ticks_ms()
        if self.t_ok is None or time.ticks_diff(now, self.t_ok) > STALE_MS:
            print("[%6d ms] Yangi ma'lumot yo'q - monitorga yuborilmadi." % self._t())
            return
        frame = build_jbd_basic(self.st)
        self.uart.write(frame)
        if SEND_CELL_FRAME and self.st.get("cells"):
            self.uart.write(build_jbd_cells(self.st))
        if VERBOSE:
            st = self.st
            temps = st.get("temps") or []
            # Harorat: batareya 0.1 K birlikda beradi, Selsiyga o'tkaziladi.
            print("[%6d ms] V=%.2f  I_xom=%d  qoldiq=%d  T=%s" % (
                self._t(), st.get("v10", 0) / 100.0, st.get("i_raw", 0), st.get("resid", 0),
                "/".join("%.1f" % (t / 10.0 - 273.15) for t in temps)))
            print("          Monitorga: %s" % hexs(frame))

    def session(self):
        # Bitta ulanish sessiyasi: ulanadi, so'ngra aloqa uzilguncha ishlaydi.
        if not self.connect_and_discover():
            return
        self.send(CMD_HELLO)
        self.wait(lambda: False, 500)            # mini-dastur kabi: hello dan keyin 0.5 s kutamiz
        t_hello = time.ticks_ms()
        t_next = time.ticks_ms()
        while self.connected:
            now = time.ticks_ms()
            if time.ticks_diff(now, t_hello) >= HELLO_EVERY_MS:
                self.send(CMD_HELLO)             # aloqani "tirik" saqlash uchun
                t_hello = now
            if time.ticks_diff(now, t_next) >= 0:
                t_next = time.ticks_add(now, POLL_INTERVAL_MS)
                self.poll_once()
                self.emit()
            self.wait(lambda: False, 20)         # 20 ms kutish (shu orada javoblar qayta ishlanadi)
        print("[%6d ms] Aloqa uzildi." % self._t())

    def run(self):
        # Cheksiz sikl: har qanday xatodan keyin tozalab, qaytadan urinadi,
        # shuning uchun qurilma o'zi tiklanadi (batareya o'chib yonsa ham).
        while True:
            try:
                self.session()
            except Exception as e:
                print("Xato:", e)
            self.cleanup()
            print("Qayta urinish 2 soniyadan keyin...")
            time.sleep(2)


Bridge().run()
