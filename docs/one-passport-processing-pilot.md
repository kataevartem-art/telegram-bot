# Visa Slots Antalya — дополнительное уведомление для обработки одного паспорта

**Версия:** 06.12.2026 · **Сфера действия:** добровольное закрытое пилотное распознавание уже сохранённого документа. Не является публичной политикой массовой загрузки и не разрешает отправку данных визовым операторам.

## Кто отвечает за обработку

**Артём Эдуардович Катаев** (физическое лицо), контакт: **kataev.artem@gmail.com**. Сервис: Telegram-бот @Visaslotsalertbot. Основное уведомление о предыдущей загрузке — [политика закрытого пилота](privacy-notice-pilot.md).

## Какие данные и для чего

Если пользователь уже загрузил собственный паспорт в индивидуальном чате, отдельной командой `/consentmrz СОГЛАСЕН` он даёт согласие на **новую ограниченную цель**: выполнить локальное автоматическое распознавание машиночитаемой зоны паспорта (MRZ) в защищённой среде Railway для подготовки черновика одной индивидуальной визовой заявки. Могут извлекаться имя и фамилия латиницей, гражданство, номер документа, дата рождения, пол, орган выдачи (трёхбуквенный код государства), срок действия. OCR используется лишь для подготовки черновика и проверки контрольных цифр MRZ.

Бот не выполняет распознавание без этого отдельного согласия. Исходный файл не загружается повторно: он расшифровывается внутри работающего процесса, локально обрабатывается Tesseract OCR, а результат **повторно шифруется** и сохраняется на том же защищённом сервере. Для общих ответов ChatGPT, GitHub, TinyFish, публичного сайта и сторонних OCR-сервисов исходный файл или извлечённые поля **не передаются**.

Контрольные цифры MRZ уменьшают вероятность ошибки, но не подтверждают личность, гражданство, подлинность паспорта или право на визу. Пользователь должен проверить результат по своему документу и отдельно подтвердить его командой `/confirmprofile`. В Telegram отображается только частично скрытый паспортный номер и ограниченные сведения.

## Правовое основание и дальнейшее использование

Обработка осуществляется по отдельному добровольному согласию владельца документа, которое можно не давать или отозвать. До самостоятельного утверждения пользователем **не допускаются** регистрация через официальную систему, передача паспортных данных визовому оператору, автоматическое бронирование, платёж или подтверждение чужой записи. Даже после подтверждения профиля указанные действия требуют соответствующего законного основания, условий конкретного оператора и обязательного участия заявителя там, где предусмотрены SMS/OTP, CAPTCHA, биометрия и оплата.

Использование Telegram-бота не обеспечивает сквозного шифрования. В облачной инфраструктуре Railway проект развёрнут в США; исходная переписка с Telegram также может обрабатываться за пределами Турции. Для международной передачи применяется тот же риск и необходимость соответствующей проверки по статье 9 KVKK, что и в основном уведомлении закрытого пилота.

## Защита и удаление

Распознанные данные сохраняются только как зашифрованный черновик, связанный с Telegram ID и временной записью об исходной загрузке. Черновик не переживает семидневный срок хранения исходного паспорта и удаляется при `/erasepassport`, автоматическом истечении срока или замене файла. Распознавание не продлевает исходный срок хранения. Отдельная запись о согласии также удаляется при `/erasepassport`. Команда `/pilotstatus` показывает состояние без раскрытия полных данных.

Сведения в инфраструктуре Telegram могут сохраняться независимо от удаления у нас. Пользователь может обратиться за доступом, исправлением, ограничением обработки и удалением по **kataev.artem@gmail.com**. Другие права предусмотрены статьёй 11 закона Турции №6698.

Проверка официальных страниц визовых операторов без личных данных возможна отдельно. Ни `/pilot`, ни `/confirmprofile` не подтверждают регистрацию или наличие забронированного слота.

---

# Türkçe kısa bilgilendirme — yalnızca kapalı pilot

**Veri sorumlusu:** Artem Eduardovich Kataev (gerçek kişi) · **İletişim:** kataev.artem@gmail.com.

Bu ek bilgilendirme, davet edilen tek kullanıcının kendi pasaportunu tekrar göndermeden, önceden şifreli olarak saklanmış belgenin makinede okunabilir bölümünü (MRZ) **yerel olarak** işleyerek taslak bir vize başvurusu hazırlamasına ilişkindir. `/consentmrz СОГЛАСЕН` komutu ile ayrı ve gönüllü açık rıza alınmadan OCR yapılmaz.

MRZ'den ad, soyad, belge numarası, uyruk, doğum tarihi, cinsiyet ve geçerlilik tarihi gibi bilgiler çıkarılabilir. Tesseract OCR yalnızca Railway sunucusunda çevrimdışı çalışır; orijinal belge ve çıkarılan veriler ChatGPT, TinyFish, GitHub, harici OCR sağlayıcıları veya vize merkezlerine gönderilmez. Çıkarılan alanlar yeniden şifrelenerek saklanır. MRZ kontrol basamakları belgenin gerçekliğini veya kişinin kimliğini kanıtlamaz. Kullanıcı, kendi belgesine göre sonucu `/confirmprofile` ile ayrıca kontrol eder.

Belge ve çıkarılan taslak veriler, asıl yüklemenin yedi günlük saklama süresini aşamaz ve `/erasepassport` komutuyla silinebilir. Telegram bot yazışmaları uçtan uca şifreli değildir; bulut altyapısı ABD'dedir ve yurt dışına veri aktarımı KVKK m.9 kapsamında ayrıca değerlendirilmelidir. KVKK m.11 kapsamındaki talepler için: kataev.artem@gmail.com.

Bu test otomatik konsolosluk/vize merkezi kaydı veya randevu rezervasyonu gerçekleştirmez. Resmî başvuru, kullanıcının gerçek seyahat amacı ve ilgili operatörün kuralları doğrultusunda ayrı yetkilendirme ve doğrulama gerektirir.
