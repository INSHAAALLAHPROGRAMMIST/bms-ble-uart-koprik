# BLE-BMS → UART köprigi

**Elektroskuterning akkumulyatori bilan monitori orasidagi aloqani tartibga soluvçi köprik.** ESP32 (MicroPython) akkumulyatorning BMS'iga Bluetooth (BLE) orqali ulanadi, undan kuçlanish, zaryad foizi va haroratlarni oladi va **skuter monitoriga UART orqali JBD formatida** yuboradi.

Qisqaça:

```
Batareya (LK8625 / LR381V10)              ESP32                       Monitor
   BLE, "3A 7E" protokoli    ───►   söraydi, öqiydi,      ───►   JBD "basic info" freymi
                                    JBD'ga tarjima qiladi         (DD 03 … 77), 9600 baud
```

[Muammo va yeçim](#muammo-va-yeçim) · [Batareya va BMS](#batareya-va-bms) · [Ulaş](#ulaş) · [Örnatiş](#örnatiş) · [Sozlamalar](#sozlamalar) · [Qanday işlaydi](#qanday-işlaydi) · [Protokollar](#protokollar) · [Tekşirilgan va tekşirilmagan](#tekşirilgan-va-tekşirilmagan) · [Nosozliklar](#nosozliklar)

## Muammo va yeçim

**Avval JBD edi.** Elektroskuter tizimida JBD turidagi BMS bor edi. Monitor JBD tilida gaplaşadi: u sekundiga bir marta «basic info» freymini (`DD 03 … 77`) kutadi, tezlik 9600 baud. Eski ESP32 kodi hech narsani özgartirmasdan BMS'ning BLE javobini monitorga **xom holda** uzatardi. Ikkala tomon bir xil tilda gaplaşgani uçun şu yetarli edi.

**Keyin batareya almaştirildi.** Yangi batareya (LK8625 / LR381V10) JBD emas. U özining BLE protokolida (`3A 7E …`) gaplaşadi. Endi xom uzatiş işlamaydi: monitor tuşunmaydigan baytlar oladi.

**Yeçim.** Monitorga tegmaymiz. ESP32 endi batareyadan maʼlumotni özi **oladi**, tuşunadi va monitor biladigan **JBD freymiga aylantirib** yuboradi. Şuning uçun kodda JBD qismi (`build_jbd_basic`, `build_jbd_cells`) saqlangan: u monitor tomoni uçun kerak, batareya tomoni uçun emas.

JBD freymining tuzilişi (uzunlik `0x28`, uç harorat, 11 baytli qöşimça qism) eski BMS'ning logik analizator yozuvidan olingan.

## Batareya va BMS

Hozirgi batareya **elektroskuterning akkumulyatori** bölib, uning BMS'i JBD emas. Maʼlumotini telefonda WeChat mini-dasturi körsatadi, ishlab çiqaruvçini şu mini-dasturning «More Info» sahifasidan aniqladim.

| | |
|---|---|
| Qurilma turi | elektroskuter akkumulyatori (BMS shu akkumulyatorning özida) |
| Batareya modeli | `LK8625` / `LR381V10` |
| Bluetooth nomi | `LK8625` |
| Mini-dastur (WeChat) | **保锂安** (Bǎolǐ'ān, «Baoli'an»), to'liq nomi 保锂安BMS智电管理系统, yaʼni «Baoli'an BMS aqlli quvvat boşqaruv tizimi» |
| Mini-dastur egasi (kompaniya) | **深圳市锂神电源科技有限公司** (Shēnzhèn Shì Lǐshén Diànyuán Kējì Yǒuxiàn Gōngsī). Inglizça tarjimasi: Shenzhen Lishen Power Technology Co., Ltd. Rasmiy lotin yozuvi tekşirilmagan |
| Xizmat toifasi (WeChat) | 设备管理 (qurilmalarni boşqaruv) |
| Bluetooth çipi | Telink, Xitoyçada 泰凌微电子 (MAC manzil boşi `A4:C1:38` bölyiça). Bu faqat çip ishlab çiqaruvçisi, BMS kompaniyasi emas |

### Akkumulyatordagi stiker va mini-dastur kodi

Akkumulyator korpusiga yopishtirilgan stikerda uç narsa bor: kvadrat QR kod (batareyani mini-dasturga boğlaş uçun, har batareyaniki özining raqami bilan), Bluetooth manzili (12 belgi, ikki nuqtasiz) va dumaloq **mini-dastur kodi**. Ishlab çiqaruvçini topişga yordam bersin deb faqat mini-dastur kodini keltiraman. Batareyaning shaxsiy QR kodi va raqami keltirilmagan.

<p align="center">
  <img src="docs/baoli-an-mini-dastur-kodi.png" width="240" alt="保锂安 WeChat mini-dasturining kodi">
</p>

Stikerdagi Xitoy matni:

| Xitoyçada | Maʼnosi |
|---|---|
| 1. 扫码连接小程序 | 1. Kodni skanerlab, mini-dasturga ulaning |
| 2. 扫描二维码或输入编号绑定电池 | 2. QR kodni skanerlang yoki raqamni kiriting va batareyani boğlang |

Kod WeChat ilovasidagi skaner bilan oçilişi kerak va **保锂安** mini-dasturini körsatişi kerak. Rasm stiker fotosuratidan qirqib olinib, oq-qora qilib tozalangan (yoruğlik notekisligi olib tashlangan, çiziqlar tiniqlaştirilgan); skanerda işlashi tekşirilmagan. Işlamasa, WeChat'da «保锂安» deb qidiring.

Eslatmalar:
- 锂神 (Lǐshén) kompaniyasi 力神 (Lìshén, Tianjin Lishen) batareya kompaniyasi bilan **bir narsa emas**, ularni adaştirmang.
- Mini-dastur egasi BMS tizimining dasturiy tomoni egasi. Batareya paketini aynan o'sha kompaniya yiğganini bu ma'lumot isbotlamaydi.
- JBD kompaniyasining BMS'i boşqa mahsulot, hozirgi batareya uning protokolida gaplaşmaydi.

## Ulaş

| ESP32 | Monitor |
|---|---|
| GND | GND |
| TX (`GPIO4`) | RX kirişi |

Tezlik 9600 baud. Eski ulaş bilan bir xil. Monitorning RX kirişi 3,3 V mantiqqa mosligini özingiz tekşiring: ESP32 3,3 V çiqaradi.

Batareya bir vaqtda **faqat bitta** qurilma bilan gaplaşadi. Telefondagi batareya ilovasi ulangan bölsa, ESP32 ulana olmaydi. ESP32 batareyaga yaqin turişi kerak.

## Örnatiş

1. ESP32'ga MicroPython örnatiladi. Kod **ESP32-C3** platasida, MicroPython 1.29 bilan sinalgan. Boşqa ESP32 platalarida ham `bluetooth` moduli bölsa işlaşi kerak, lekin sinalmagan.
2. `main.py` ni oçib, `TARGET_ADDR` ga batareyaning Bluetooth manzilini (MAC) yozing. Manzil batareyadagi stikerda ikki nuqtasiz (`AABBCCDDEEFF`) yoziladi, kodga ikki nuqta bilan yozing (`AA:BB:CC:DD:EE:FF`). Yoki BLE skaner ilovasida (masalan, nRF Connect) «LK8625» nomli qurilma sifatida körinadi. Fayldagi `AA:BB:CC:DD:EE:FF` faqat namuna.
3. Faylni plataga **`main.py`** nomi bilan saqlang (Thonny: Fayl → Saqlaş → MicroPython qurilmasi). Plata qayta yoqilganda kod özi boşlanadi.
4. Konsolda (Thonny'dagi Shell) `Ulandi, notify yoqildi. Ko'prik ishlayapti.` yozuvini körişingiz kerak.

Konsol çiqişi namunasi:

```
UART tayyor: TX=GPIO4, baudrate=9600
[     1 ms] Batareyaga ulanilmoqda: AA:BB:CC:DD:EE:FF
[  2813 ms] Ulandi, notify yoqildi. Ko'prik ishlayapti.
[  3648 ms] V=66.72  I_xom=0  qoldiq=4370  T=20.5/20.5/23.0
          Monitorga: DD 03 00 28 1A 10 ...
```

`DD 03 00 28` = JBD «basic info» boşi, maʼlumot uzunligi `0x28` (40 bayt). `1A 10` = `0x1A10` = 6672, yaʼni 66,72 V.

## Sozlamalar

Hammasi `main.py` boşidagi «SOZLAMALAR» blokida.

| Nom | Maʼnosi |
|---|---|
| `TARGET_ADDR` | Batareyaning Bluetooth manzili (MAC) |
| `UART_ID`, `UART_TX_PIN`, `UART_BAUDRATE` | Monitorga çiqadigan UART: 1-UART, `GPIO4`, 9600 baud |
| `POLL_INTERVAL_MS` | Monitorga qançalik tez yangilaniş yuboriladi (1000 ms) |
| `STALE_MS` | Shuncha vaqt yangi maʼlumot kelmasa, monitorga yuboriş töxtaydi (5000 ms). Eskirgan raqam körsatilmasligi uçun |
| `HELLO_EVERY_MS` | Batareyaning ilovasi kabi vaqti-vaqti bilan «salom» (`0x50`) yuborilişi |
| `NOMINAL_AH` | Zaryad foizi shkalasi: xom maydon / 50 = foiz (`5000` = 100 %) |
| `CURRENT_FACTOR`, `CURRENT_SIGN` | Tok birligi va ishorasi (tekşirilmagan, pastga qarang) |
| `FET_STATUS`, `JBD_VERSION`, `PRODUCTION_DATE`, `EXT_TAIL` | JBD freymidagi özgarmas maydonlar |
| `MAX_NTC` | JBD freymiga köpi bilan neçta harorat sensori qöşiladi (3) |
| `SEND_CELL_FRAME` | `True` bölsa, yacheykalar kuçlanişi freymi (`DD 04`) ham yuboriladi |
| `VERBOSE` | `True` bölsa, har freym konsolga ham yoziladi |

## Qanday işlaydi

1. **Ulaniş.** Batareyaga manzil bölyiça ulanadi, `ffe0` xizmatini, `ffe1` (batareya → ESP32) va `ffe2` (ESP32 → batareya) kanallarini topadi va `ffe1` da notify'ni yoqadi.
2. **Sörov.** Har sekundda uç buyruq yuboradi: asosiy maʼlumot (`0x1E`), harorat (`0x1F`), yacheykalar (`0x20`). Javoblar bölaklab kelişi mumkin, `Parser` ularni birlaştirib, nazorat yiğindisini tekşiradi.
3. **Tarjima.** Olingan qiymatlardan JBD `0x03` freymi yasaladi (kuçlanish, tok, qoldiq siğim, zaryad foizi, haroratlar).
4. **Yuboriş.** Freym UART orqali monitorga ketadi. 5 soniya yangi maʼlumot kelmasa, yuboriş töxtaydi.
5. **Tiklaniş.** Aloqa uzilsa yoki xato çiqsa, ESP32 ulanişni tozalab, 2 soniyadan keyin qaytadan urinadi. Batareya öçib-yonsa ham qurilma özi tiklanadi.

Kod ichida har qadam izohlangan; boşlaş uçun `main.py` dagi `Bridge` sinfidan (`run` → `session` → `connect_and_discover`) öqiş qulay.

## Protokollar

### Batareya tomoni («3A 7E», BLE)

```
So'rov : 3A 7E 01 01 <CMD> 00 <CHK>
Javob  : 3B 7E 01 01 <CMD> <LEN> <DATA…> <CHK>
CHK    = oldingi baytlar yig'indisi, past 8 bit
```

| CMD | Maʼnosi | Maʼlumotdan olinadigan |
|---|---|---|
| `0x1E` | asosiy | kuçlanish (10 mV), tok (xom birlik), qoldiq siğim |
| `0x1F` | harorat | har sensor uçun qiymat (0,1 K) |
| `0x20` | yacheykalar | har yacheyka kuçlanişi (mV), balans bitlari |
| `0x50` | salom | yuboriladi, javobi ishlatilmaydi |

BLE xizmati: `00010203-0405-0607-0809-0a0b0c0dffe0` (ichida `…ffe1` notify va `…ffe2` write).

### Monitor tomoni (JBD, UART)

```
DD 03 00 <uzunlik> <ma'lumot> <chk16> 77
chk16 = 0x10000 − (holat + uzunlik + ma'lumot yig'indisi)
```

`0x03` freymining maʼlumot qismi (aksi aytilmasa, 2 bayt, yuqori bayt avval):

| Joy | Maydon |
|---|---|
| 0 | umumiy kuçlanish (10 mV) |
| 2 | tok (10 mA, ishorali) |
| 4 | qoldiq siğim (10 mAh) |
| 6 | nominal siğim (10 mAh) |
| 8 | sikllar soni (har doim 0) |
| 10 | ishlab çiqarilgan sana (0) |
| 12–15 | balans holati |
| 16 | himoya bayroqlari (0) |
| 18 | versiya (1 bayt) |
| 19 | zaryad foizi (1 bayt) |
| 20 | FET holati (1 bayt, doim 3) |
| 21 | yacheykalar soni (1 bayt) |
| 22 | harorat sensorlari soni (1 bayt) |
| 23… | har sensor uçun harorat (0,1 K), keyin eski BMS'dan nusxalangan 11 baytli qöşimça qism |

## Tekşirilgan va tekşirilmagan

**Haqiqiy batareyada tekşirilgan:**
- BLE ulaniş, xizmat va kanallarni topiş, notify yoqiş, sörov va javob formati.
- Zaryad foizi = xom maydon / 50. Batareyaning özi ilovasi bilan solişstirildi: xom `4375` → 87,5 %, ilova ham 87,5 % körsatdi.

**Tekşirilmagan** (yozilganda batareya 0 A da turgan edi):
- Tok birligi va ishorasi (`CURRENT_FACTOR`, `CURRENT_SIGN`). Zaryad paytida tok teskari çiqsa, `CURRENT_SIGN = -1` qiling.
- FET holati, himoya bayroqlari, sikllar soni: monitorga özgarmas qiymat ketadi (`3`, `0`, `0`). Monitor faqat kuçlanış va foizni körsatgani uçun bu muhim emas.
- Qoldiq siğimning aniq birligi.

## Nosozliklar

| Belgi | Ehtimoliy sabab |
|---|---|
| `Ulanib bo'lmadi` | Batareya uzoqda, MAC xato yoki batareya telefon ilovasi bilan band. Ilovani yoping |
| `ffe0 xizmati topilmadi` | Batareya boşqa model; UUID'lar boşqaça bölişi mumkin |
| `Yangi ma'lumot yo'q` | Batareya javob bermayapti. 5 soniyadan keyin monitorga yuboriş töxtaydi |
| Konsolda hec narsa körinmaydi (ESP32-C3) | Plata öz USB'si orqali ulanadi, RST yoki qayta ulaşda COM port bir lahza yöqolib qaytadi, Thonny aloqani yöqotadi. Interpretator «MicroPython (ESP32)» va töğri port bölsin, Stop/Restart (Ctrl+F2), keyin Shell'da Ctrl+D bosing |
| Monitor hec narsa körsatmaydi | Konsolda `Monitorga: DD 03 …` çiqayaptimi tekşiring; GND ulangani, TX `GPIO4` ekani va tezlik 9600 ekanini tekşiring |
| Foiz notöğri | `NOMINAL_AH` ni tekşiring |

## Fayllar

| Fayl | Mazmuni |
|---|---|
| `main.py` | Butun dastur: batareya protokoli, JBD freymlari, BLE köprik |

## Litsenziya

Bu loyiha **Hippocratic License 3.0** (Copyleft va Military Activities modullari) hamda muallifning qö'şimça şartlari ostida beriladi: [`LICENSE`](LICENSE) (huquqiy kuçi inglizça matnda), özbekça tuşuntirma: [`LICENSE-uz.md`](LICENSE-uz.md).

Qisqaça: kod bepul va ochiq, lekin **qurol va mudofaa sanoatida, insonlar hayotiga xavf soluvçi tizimlarda, harom oziq-ovqat (spirtli içimlik, çöçqa, it, muşuk, eşak göşti va boşqalar) sanoatida hamda inson axloqi, ta'limi va tarbiyasiga ziyon yetkazuvçi sohalarda ishlatilmaydi.** Bu litsenziya ishlatiş sohasini çeklagani uçun «oçiq manba» (OSI) litsenziyasi emas.
