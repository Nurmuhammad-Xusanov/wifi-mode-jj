# wifi-mode-jj — oddiy tilda to'liq qo'llanma

Bu qo'llanma `wifi-mode-jj` dasturini **birinchi marta** ishlatayotgan odam uchun
yozilgan. Buyruqlar va ular nima qilishini sodda tilda tushuntiraman. Terminal
haqida ozgina tasavvur bo'lsa kifoya.

---

## 1. Bu nima va u qayerda?

`wifi-mode-jj` — Wi-Fi kartangiz bilan "hiyla"lar qiladigan bitta buyruqli dastur.
U quyidagilarni qila oladi:

- atrofdagi Wi-Fi tarmoqlarni ko'rish;
- birovni Wi-Fi dan uzish (deauth);
- atrofda kim borligini passiv "eshitish" (radar);
- soxta Wi-Fi nomlari chiqarish (beacon), shu jumladan "yuguruvchi matn";
- WPS orqali router parolini topish;
- routerning "tanishuv" yozuvidan parolni lug'at bilan izlash (crack);
- bir xil nomli soxta Wi-Fi va soxta "parol kiritish" sahifasi ochish (evil twin).

**Fayllar joyi:** `/home/nismo/Projects/wifi-mode-v2/`
**Terminalda nomi:** `wifi-mode-jj` (qisqa yo'l `~/.local/bin/wifi-mode-jj` ga
o'rnatilgan, shuning uchun qayerdan turib bo'lsa ham ishlaydi).

Tekshirish:

```bash
wifi-mode-jj --help
```

Yordam matni chiqsa — hammasi joyida.

---

## 2. Ishni boshlashdan oldin bilib qo'yish kerak bo'lgan 4 narsa

1. **Bitta karta — bitta ish.** Noutbukdagi bitta Wi-Fi kartasi bir vaqtda faqat
   bitta ishni qila oladi: yoki oddiy internetda, yoki "monitor"da, yoki AP bo'lib.
   Shuning uchun buyruq ishlayotganda noutbukning Wi-Fi ulanishi bir necha soniya
   uzilib turadi. Buyruq tugagach (yoki Ctrl-C bosilganda) karta o'zi avvalgi
   holatiga qaytadi va internet qayta ulanadi.
2. **Ctrl-C xavfsiz.** Istalgan paytda `Ctrl-C` bossangiz, dastur hamma narsani
   to'xtatib, Wi-Fi ni joyiga qaytaradi. Kompyuterni o'chirmang yoki terminalni
   yopmang — shuning uchun `Ctrl-C` ni ishlating.
3. **`sudo` so'rashi mumkin.** Karta rejimini o'zgartirish uchun administrator
   huquqi kerak; dastur buni o'zi so'raydi. Parol so'rasa, kompyuter parolingizni
   kiritasiz.
4. **Faqat o'z tarmog'ingizda yoki ruxsat berilgan joyda sinang.** Birovning
   Wi-Fi sini uzish yoki parolini izlash — ruxsatsiz qilinsa noqulay holat.

---

## 3. Eng oson yo'l — menyu

Hech narsa yodlashni xohlamasangiz, shunchaki:

```bash
wifi-mode-jj
```

Ekranda menyu chiqadi:

```
 1) scan for APs
 2) monitor mode
 3) back to managed/connect
 4) deauth
 5) status
 6) reset (stuck card)
 7) watch deauths
 8) diag (RX+inject check)
 9) clean temp files
10) radar (probe requests)
11) beacon spam / SSID marquee
12) WPS PixieDust
13) PMKID / handshake capture + hashcat
14) evil twin + captive portal
15) clients (qaysi qurilma qaysi Wi-Fi'ga ulangan)
16) clients --lan (o'z tarmog'ingizdagi qurilmalar nomi)
17) autopwn (WPS + crack + hisobot)
18) report (hamma natija bitta faylda)
 q) quit
```

Raqamni yozib Enter bosasiz. Har bir band tugagach "enter to continue" deydi.
Chiqish: `q`.

Pastda esa har bir buyruqni to'g'ridan-to'g'ri yozib ishlatish ham mumkin.

---

## 4. Har bir buyruq — sodda tilda

### 4.1. `status` — holatni ko'rish

```bash
wifi-mode-jj status
```

Karta hozir qanday holatda (oddiy / monitor / AP), qaysi kanalda, qaysi drayver,
internetga ulanganmi — hammasini ko'rsatadi. Hech narsani o'zgartirmaydi,
`sudo` ham so'ramaydi.

### 4.2. `scan` — atrofdagi Wi-Fi'larni ko'rish

```bash
wifi-mode-jj scan              # hammasi
wifi-mode-jj scan HomeWiFi     # nomida "HomeWiFi" borlari
```

Jadval chiqadi: signal kuchi, kanal, tarmoq nomi (SSID) va uning manzili
(BSSID). Deauth yoki WPS uchun aynan shu BSSID va kanal kerak bo'ladi.

### 4.3. `diag` — karta "jonli"ligini tekshirish

```bash
wifi-mode-jj diag
```

Karta monitor rejimga o'tib, eng kuchli tarmoq kanalida kadr eshitishini va
"injection" (kadr yuborish) ishlashini tekshiradi. Oxirida `ok injection is
working` chiqsa — karta sog'lom. Biror narsa ishlamayotgan bo'lsa, birinchi
navbatda shu buyruqni ishlatib ko'ring.

### 4.4. `deauth` — birovni Wi-Fi dan uzish

```bash
wifi-mode-jj deauth                      # ro'yxatdan nishonni tanlaysiz
wifi-mode-jj deauth -a BSSID -c KANAL    # to'g'ridan-to'g'ri bitta tarmoqqa
wifi-mode-jj deauth -a BSSID -c KANAL -n 20   # 20 marta urib to'xtaydi
```

Klientlarni tarmoqdan uchiradi. Telefon odatda 1 soniyada qayta ulanadi, shuning
uchun bu "uzoq muddatli uzilish" emas, balki "turtki" (masalan, qayta ulanishga
majburlash uchun). `-n 0` — Ctrl-C gacha davom etadi.

### 4.5. `watch` — kadrlarni ko'rish

```bash
wifi-mode-jj watch
```

Deauth kadrlari chiqayotganini ko'rsatadi. Boshqa terminalda `watch` turib,
ikkinchisida `deauth` qilsangiz, kadrlar ketayotganini ko'rasiz.

### 4.6. `mon` / `managed` — qo'lda rejim almashtirish

```bash
wifi-mode-jj mon        # monitor rejimga o'tish
wifi-mode-jj managed    # oddiy holatga qaytish
```

Odatda kerak emas — boshqa buyruqlar buni o'zi qiladi. Faqat karta "qotib"
qolsa ishlatasiz.

### 4.7. `reset` va `clean` — karta qotib qolsa

```bash
wifi-mode-jj reset     # kartani majburan normal holatga qaytaradi
wifi-mode-jj clean     # vaqtinchalik fayllarni tozalaydi
```

Agar internet yo'qolsa yoki "stuck" xatolari chiqsa: avval `reset`, keyin
`clean`. Keyin yana `scan` qilib ko'ring.

---

### 4.8. `radar` — atrofda kim borligini ko'rish (passiv)

```bash
wifi-mode-jj radar                     # 1,6,11 kanallarni aylanib turadi
wifi-mode-jj radar -t 60               # 60 soniya ishlab to'xtaydi
wifi-mode-jj radar -c 6                # faqat 6-kanalda
wifi-mode-jj radar -t 120 --notify     # yangi/tanish qurilma kelganda bildirishnoma
```

Telefonlar Wi-Fi yoqiq bo'lsa, atrofga "men shu tarmoqlarni qidiryapman" degan
so'rov yuboradi. Radar shularni eshitib jadvalda ko'rsatadi:

- qurilma manzili (MAC), ishlab chiqaruvchi (Apple, Samsung va h.k.);
- signal kuchi (yaqinlik);
- telefon qidirayotgan Wi-Fi nomlari (uydagi, ishdagi nomlar);
- yashirin tarmoqlarning haqiqiy nomlari.

Radar **hech narsa yubormaydi** — faqat quloq soladi. Natijalar
`captures/radar-<vaqt>.csv` fayliga yoziladi. Chiqish uchun `Ctrl-C`.

`--notify` qo'shsangiz: yangi qurilma paydo bo'lganda ekranda bildirishnoma
chiqadi va terminal "qo'ng'iroq" qiladi. Ko'rilgan qurilmalar
`captures/radar-known.json` faylida eslab qolinadi — keyingi safar ular
"tanish" (jadvalda `*`) bo'lib, "Tanish qurilma keldi" deb xabar beradi.
Eslatma: telefonlar MAC manzilini tez-tez almashtiradi, shuning uchun ba'zi
qurilmalar har safar "yangi" bo'lib ko'rinishi mumkin.

### 4.9. `beacon` — soxta Wi-Fi nomlari chiqarish

```bash
wifi-mode-jj beacon                                  # tayyor kulgili nomlar
wifi-mode-jj beacon -t "Free WiFi" -t "Guest" -c 6   # o'z nomlaringiz
wifi-mode-jj beacon -f ssids.txt -c 11               # fayldan nomlar
wifi-mode-jj beacon -T "KIRISH BEPUL >> 123456" -c 6 --step 400
```

Atrofdagi telefonlarning Wi-Fi ro'yxatida siz yozgan soxta tarmoqlar paydo
bo'ladi. `-T` varianti qiziqroq: bitta tarmoq nomi matn bo'ylab "yugurib"
turadi (bitta BSSID ichida SSID o'zgaradi). `--time 30` — 30 soniyadan keyin
o'zi to'xtaydi; `-s 200` — sekundiga 200 ta kadr (tezlik).

Bu hech kimni uzmaydi, faqat "ko'rinish" yasaydi.

### 4.10. `wps` — WPS orqali parolni topish

```bash
wifi-mode-jj wps                   # WPS'li tarmoqlar ro'yxati → tanlash
wifi-mode-jj wps HomeWiFi          # faqat shu nomli tarmoqlar
wifi-mode-jj wps -a -t 30          # hammasini, har biriga 30 soniya
wifi-mode-jj wps HomeWiFi -r 3     # har biriga 3 martagacha urinish
```

WPS — routerdagi "PIN bilan tez ulanish" xizmati. Ko'p routerlarda u zaif:
dastur PIN'ni topib, keyin routerdan **haqiqiy Wi-Fi parolini** oladi. Natija
shunday chiqadi:

```
  *** WPS OPEN ***  HomeWiFi
  PIN: 12345670
  WPA PSK: '12345678'
```

Bu yerda **WPA PSK** — Wi-Fi paroli. `PIN` esa faqat WPS uchun, oddiy parol
maydoniga yozilmaydi.

Muhim:
- Ba'zi tarmoqlarda birinchi urinish muvaffaqiyatsiz bo'ladi, ikkinchisida
  ishlaydi — shuning uchun dastur standart bo'yicha 2 marta urinadi (`-r` bilan
  o'zgartirish mumkin).
- Ba'zi routerlar PixieDust'ga "tuzatilgan" bo'ladi yoki signal kuchsiz bo'lsa
  chiqmasligi mumkin — sababini dastur o'zi yozib beradi.
- `-k` qo'shsangiz, PIN'ni sekin birma-bir sinashni ham boshlaydi (uzoq, ba'zi
  routerlar WPS ni bloklashi mumkin).

### 4.11. `crack` — tanishuv yozuvidan parolni topish (hashcat)

```bash
wifi-mode-jj crack                          # scan + 180 s yig'ish + parol izlash
wifi-mode-jj crack HomeWiFi -T 120          # faqat shu nomli tarmoq, 120 s
wifi-mode-jj crack -p HomeWiFi -c 5a -T 120 # faqat 2.4 GHz ch 5
wifi-mode-jj crack -T 60 --no-crack         # faqat yig'ish, keyin qo'lda crack
wifi-mode-jj crack -H hash.22000 -w lugat.txt   # tayyor hash faylini crack qilish
wifi-mode-jj crack -H hash.22000 --show     # topilgan parollarni ko'rsatish
```

Bu usul WPS'ga bog'liq emas. Wi-Fi tarmoqda router va telefon "tanishayotganda"
almashadigan maxsus yozuv (PMKID yoki EAPOL) yozib olinadi, keyin kompyuter
o'sha yozuvni lug'atdagi parollar bilan solishtirib chiqadi.

- `-T 120` — yig'ish vaqti (soniya). Kanalga kamida 8 soniya beriladi.
- `wordlists/rockyou.txt` — 14 million mashhur parol (bir marta yuklab qo'yilgan).
- `-w boshqa_fayl.txt` — o'z lug'atingizni berish.
- Topilsa, ekranda `HomeWiFi  password: ...` chiqadi va
  `captures/sessions/cracked-...txt` ga yoziladi.

Cheklov: parol lug'atda bo'lishi kerak; WPA3-only tarmoqlar bu usulda
ochilmaydi; ba'zi routerlar PMKID yubormaydi va tarmoqda faol qurilma bo'lmasa
yozuv yig'ilmasligi mumkin.

### 4.12. `twin` — soxta Wi-Fi va "parol so'rovchi" sahifa (evil twin)

```bash
wifi-mode-jj twin                             # ro'yxatdan tarmoq tanlaysiz
wifi-mode-jj twin -s "Free WiFi" -c 6         # skan qilmasdan, o'z nomingiz bilan
wifi-mode-jj twin HomeWiFi -d                 # HomeWiFi nusxasi + aslini uzib turish
wifi-mode-jj twin HomeWiFi -p 12345678 -T hotel   # parolli (WPA2) nusxa + mehmonxona sahifasi
wifi-mode-jj twin -s "Airport" -c 11 -T airport   # aeroport uslubidagi sahifa
```

Dastur tanlangan tarmoq bilan **bir xil nomli** soxta Wi-Fi ochadi. Ulangan
qurilmaning brauzerida "Tarmoq yangilandi, Wi-Fi parolingizni qayta kiriting"
degan sahifa chiqadi. Kiritilgan parollar ekranda `CREDS ...` bo'lib ko'rinadi
va `captures/sessions/twin-....log` ga yoziladi.

- `-d` qo'shilsa, asl tarmoq ham fonda uzib turiladi (klientlar soxta tarmoqqa
  o'tishi osonlashadi).
- `-p PAROL` — soxta tarmoqni **parolli (WPA2)** qilib ochadi. Parolni bilgan
  qurilmalar (masalan, siz WPS/crack bilan topgan haqiqiy parol) o'zi avtomatik
  ulanadi; BSSID ham asl tarmoqnikiga o'xshab qo'yiladi.
- `-b BSSID` — soxta AP ning manzilini qo'lda berish (masalan
  `02:aa:bb:cc:dd:ee`).
- `-T shablon` — sahifa ko'rinishi: `default` (standart), `hotel` (mehmonxona),
  `airport` (aeroport), `cafe` (kafe), `isp` (provayder). Matn, sarlavha va rang
  shablonga qarab o'zgaradi.
- Faqat 2.4 GHz (kanal 1–13) da ishlaydi.
- Sahifa internet bermaydi — "Tasdiqlandi" deb ko'rsatadi, xolos.
- Bu **o'quv/demo** maqsadida ishlatiladigan narsa: kiritilgan parol haqiqiy
  ekaniga kafolat yo'q.

### 4.13. `clients` — qaysi qurilma qaysi Wi-Fi'ga ulangan

```bash
wifi-mode-jj clients                  # ko'rinadigan hamma AP kanalida 15 soniya kuzatadi
wifi-mode-jj clients HomeWiFi -t 20   # faqat shu nomli tarmoq
wifi-mode-jj clients -c 5,9 -t 12     # faqat shu kanallarda
wifi-mode-jj clients --lan            # o'z tarmog'ingizdagi qurilmalarning NOMI bilan
```

**Monitor rejimi (passiv):** tarmoq kanalida kadrlarni yozib, qaysi **qurilma
(MAC manzili)** qaysi **AP (router) bilan** gaplashayotganini jadval qilib
beradi: MAC, ishlab chiqaruvchi, signal kuchi, kadrlar soni, oxirgi faollik.
Natijalar `captures/clients-<vaqt>.csv` ga saqlanadi.

**Muhim:** Wi-Fi kadrlarida qurilmaning **aniq nomi** (masalan "Galaxy A54",
"iPhone 15") bo'lmaydi — faqat MAC manzili va ishlab chiqaruvchi bo'ladi
(ko'pincha telefonlar MAC'ni "random" qilib yashiradi). Aniq nomni bilish uchun
`--lan` ishlatiladi:

**`clients --lan`** — sizning tarmog'ingizda (yoki noutbuk ochgan hotspot'da)
turgan qurilmalarni nomi bilan ko'rsatadi: IP, MAC, ishlab chiqaruvchi,
qurilma nomi (masalan, `Android_XXXJ8MQ8`, `iPhone`, televizor modeli) va
xizmatlari. Nomlar qurilmalarning o'zi e'lon qiladigan ma'lumotlardan (mDNS,
SSDP/UPnP, nmap, ARP) olinadi. Natija `captures/lan-<vaqt>.csv` ga saqlanadi.
Faqat o'z tarmog'ingizda ishlaydi (begona Wi-Fi ichidan nom ko'rinmaydi).

### 4.14. `autopwn` — hammasini bitta buyruqda: WPS → crack → hisobot

```bash
wifi-mode-jj autopwn                  # hamma AP: WPS (2×25 s), keyin crack (90 s)
wifi-mode-jj autopwn HomeWiFi         # faqat shu nomli tarmoq(lar)
wifi-mode-jj autopwn -t 15 -r 1 -T 20 # vaqtlarni qisqartirish (sinov uchun)
wifi-mode-jj autopwn --no-wps         # faqat crack
wifi-mode-jj autopwn --no-crack       # faqat WPS
```

Nima qiladi:
1. Atrofdagi tarmoqlarni skanerlab, jadval ko'rsatadi.
2. WPS yoqilgan har bir tarmoq uchun PIN/parolni topishga urinadi (`-t` soniya,
   `-r` marta).
3. Paroli topilmagan tarmoqlar uchun "tanishuv" yozuvini yig'ib, hashcat bilan
   lug'atdan izlaydi (`-T` soniya yig'ish, `-w` lug'at).
4. Oxirida **hisobot fayli** yozadi: `captures/report-<vaqt>.md` — har bir tarmoq
   uchun: nomi, BSSID, kanal, vendor, usul, PIN, parol, holat. Ekranda esa qisqa
   xulosa jadvali chiqadi.

Ogohlantirish: to'liq ishlashi uzoq bo'lishi mumkin (WPS urinishlari + crack +
hashcat ~5 daqiqa). Sinov uchun `-t 10 -r 1 -T 16` kabi kichik vaqtlar bering.

### 4.15. `report` — barcha natijalarni bitta faylga yig'ish

```bash
wifi-mode-jj report
```

`captures/` va `captures/sessions/` dagi hamma natijalarni (WPS parollari,
crack parollari, radar qurilmalari, LAN qurilmalari, AP→klient jadvali) bitta
Markdown hisobotga yig'adi: `captures/sessions/report-<vaqt>.md`. Ekranda
topilgan parollar jadvali ko'rsatiladi. Bu buyruq hech narsani o'zgartirmaydi,
faqat o'qiydi.

---

## 5. Amaliy retseptlar

### "Atrofda kim bor?" — passiv kuzatish
```bash
wifi-mode-jj radar -t 60
```

### "Do'stlarga kulgili Wi-Fi ko'rsatish"
```bash
wifi-mode-jj beacon -T "KIRISH BEPUL >> 1234567890" -c 6 --time 20
```

### "O'z routerim WPS'ga zaifmi?"
```bash
wifi-mode-jj wps Mening_uyim
```

### "Parolni unutdim" (o'z routerim)
```bash
wifi-mode-jj wps Mening_uyim
# chiqmasa:
wifi-mode-jj crack -p Mening_uyim -T 180
```

### "Klientni bir uzib, qayta ulanishga majburlash"
```bash
wifi-mode-jj deauth
```

### "Soxta portalni ko'rsatish"
```bash
wifi-mode-jj twin -s "Bepul WiFi" -c 6
```

---

## 6. Natijalar qayerda saqlanadi?

Hammasi `~/Projects/wifi-mode-v2/` ichida:

- `captures/` — yozib olingan fayllar (`.pcapng`), hash fayllar (`.22000`),
  radar CSV'lari;
- `captures/sessions/` — WPS natijalari (`WPS-RESULT-*.txt`), loglar, twin
  parollari, topilgan parollar (`cracked-*.txt`);
- `captures/hashcat.pot` — topilgan parollar "xotirasi" (qayta qidirmaslik uchun);
- `wordlists/rockyou.txt` — mashhur parollar ro'yxati.

---

## 7. Ko'p uchraydigan muammolar

| Muammo | Sabab / yechim |
|---|---|
| Internet yo'qoldi, karta qotdi | `wifi-mode-jj reset` keyin `wifi-mode-jj managed` |
| `scan` bo'sh chiqdi | `wifi-mode-jj reset`, keyin qayta `scan` |
| `radar` hech narsa ko'rsatmayapti | Xonalar tinch; `-c 1,6,11` bilan uzoqroq turing |
| `beacon` ko'rinmayapti | Boshqa kanalni sinang (`-c 1`, `-c 6`, `-c 11`); qurilma yaqin bo'lsin |
| `wps` "M1 bor, M2 javob yo'q" deydi | Karta xususiyati; `-r 4` bilan bir necha marta urinib ko'ring |
| `wps` "AP darhol uzib yubordi" deydi | Signal kuchsiz yoki AP WPS sessiyasini yopadi; yaqinlashib `-r 4` |
| `crack` "no hash found" | Yig'ish vaqtini oshiring (`-T 180`), bitta tarmoqqa qarating, tarmoqda telefon faol bo'lsin |
| `hashcat` uzoq ishlayapti | Normal: 14 mln parol ~5 daqiqa; katta lug'at soatlab |
| Twin'da sayt ochilmadi | Telefon soxta tarmoqqa ulanganiga ishonch qiling; sahifani yangilang |
| `clients --lan` nom ko'rsatmayapti | Qurilma o'z nomini e'lon qilmaydi; vendor/IP ko'rinadi, nomi `-` bo'ladi |
| `autopwn` uzoq davom etyapti | Normal: WPS + crack + hashcat. Sinovga `-t 10 -r 1 -T 16` bering |

---

## 8. Xulosa — bitta varaqda eslatma

```bash
wifi-mode-jj                 # menyu (eng oson)
wifi-mode-jj status          # holat
wifi-mode-jj scan [nom]      # Wi-Fi'larni ko'rish
wifi-mode-jj diag            # karta sog'ligi
wifi-mode-jj deauth          # uzish
wifi-mode-jj watch           # kadrlarni ko'rish
wifi-mode-jj reset && wifi-mode-jj clean   # qotib qolsa

wifi-mode-jj radar -t 60                             # kim atrofda
wifi-mode-jj radar -t 120 --notify                   # yangi/tanish qurilma bildirishnomasi
wifi-mode-jj beacon -T "MATN" -c 6 --time 20         # soxta Wi-Fi / yuguruvchi matn
wifi-mode-jj wps NOM -a -t 30                        # WPS orqali parol
wifi-mode-jj crack NOM -T 120                        # hashcat bilan parol
wifi-mode-jj crack -H HASH --show                    # topilganlarni ko'rish
wifi-mode-jj twin -s "NOM" -c 6                      # evil twin + portal
wifi-mode-jj twin NOM -p PAROL -T hotel -d           # parolli WPA2 twin + deauth
wifi-mode-jj clients                                 # qaysi qurilma qaysi AP'da
wifi-mode-jj clients --lan                           # o'z tarmoqimdagi qurilmalar nomi
wifi-mode-jj autopwn                                 # WPS + crack + hisobot (bittada)
wifi-mode-jj report                                  # hamma natija bitta faylda
```

**Eslatma:** `Ctrl-C` — xavfsiz to'xtatish. Faqat o'z yoki ruxsat berilgan
tarmoqlarda foydalaning.
