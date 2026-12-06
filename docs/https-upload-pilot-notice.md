# Visa Slots Antalya — прямой HTTPS-канал: уведомление для закрытого теста

**Версия: 06.12.2026. ТОЛЬКО ЗАКРЫТОЕ ТЕХНИЧЕСКОЕ ТЕСТИРОВАНИЕ.**
**НЕ ОТПРАВЛЯЙТЕ НАСТОЯЩИЕ ПАСПОРТА.** Публичный приём не запущен.

## Русская версия

**Ответственный за обработку:** Артём Эдуардович Катаев (физическое лицо). Контакт: kataev.artem@gmail.com.

**Цель:** проверка прямой защищённой HTTPS-передачи **искусственного тестового JPG/PNG/PDF** с использованием одноразовой ссылки, серверного шифрования, ограничения срока хранения и удаления. В данный момент через этот канал не проводится запись к визовым операторам, не распознаётся паспорт и не формируется официальная анкета.

**Категории данных:** Telegram chat ID допущенного участника; короткоживущий случайный идентификатор ссылки; время её использования; загруженное вымышленное изображение или PDF до 6 МБ; время загрузки и удаления. Используйте только полностью синтетические данные, не настоящие паспортные номера, имена или даты рождения.

**Процесс:** допущенный участник получает в личном Telegram-чате командой /secureupload индивидуальную ссылку сроком действия 10 минут. Документ отправляется **из браузера напрямую по HTTPS** на отдельный сервер Railway, а не в файле Telegram-чата. Перед отправкой участник подтверждает согласие на веб-форме.

**Хранение:** файл шифруется Fernet до записи на отдельный постоянный диск Railway, сохраняется под случайным именем без персональных идентификаторов и удаляется после семи суток при ближайшей ежечасной проверке. При повторной тестовой загрузке предыдущая копия удаляется. Одноразовая ссылка повторно использоваться не может. Операционные резервные копии или журналы инфраструктуры могут иметь отдельные сроки хранения, которые необходимо проверить перед реальным запуском.

**Сервер:** отдельный сервис Railway размещён за пределами Турции, возможно в США. **Для реальных паспортов** требуется отдельная проверка KVKK, включая основание обработки и международной передачи, доступ к данным, договоры с процессорами, угрозы, порядок удаления и реагирования на инциденты. Этот текст не заменяет юридически утверждённого публичного уведомления.

**Права:** вопросы, информация, доступ и удаление по закону KVKK: kataev.artem@gmail.com. Для удаления тестового документа из веб-шлюза до семи дней можно обратиться по email; функция автоматического удаления включена. Команда /erasepassport применяется к отдельному хранилищу Telegram-бота и **не удаляет** файл из веб-шлюза. В будущем необходима единая функция удаления всех копий по запросу.

**Важно:** хотя файл не отправляется через Telegram, само приглашение-ссылка передаётся через Telegram. Любой человек, получивший ссылку до её использования и истечения срока, теоретически может открыть форму; не пересылайте её. Этот механизм не доказывает подлинность или принадлежность документа.

## Türkçe kısa bilgilendirme (yalnızca kapalı test)

**Veri sorumlusu:** Artem Eduardovich Kataev (gerçek kişi). İletişim: kataev.artem@gmail.com. **Sürüm:** 06.12.2026.

Bu HTTPS yükleme sistemi **yalnızca davetli kullanıcıların sahte/test belgeleri** ile yapılan teknik kontrol içindir. Gerçek pasaport yüklemeyiniz. /secureupload komutuyla 10 dakika geçerli tek kullanımlık bağlantı oluşturulur. Kullanıcı yükleme formunda onay verir ve belge doğrudan HTTPS üzerinden Railway sunucusuna gönderilir; Telegram'a belge eklenmez.

İşlenen kategoriler: Telegram sohbet kimliği, kısa süreli tek kullanımlık davet kodu, yükleme ve silme zamanı, yapay JPG/PNG/PDF test dosyası (azami 6 MB). Dosya sunucuda şifrelenir ve 7 gün sonunda saatlik kontrolle silinir; yeni bir dosya gönderilirse önceki kopya silinir.

Railway altyapısı Türkiye dışında bulunabilir. Gerçek kişisel veri ve pasaport alımından önce 6698 sayılı KVKK'nın yurt dışına aktarım (madde 9) ve aydınlatma yükümlülüğü (madde 10) dahil tüm uygunluk koşulları ayrıca değerlendirilmelidir. Yalnızca bu test bildirimine dayanarak gerçek belgelerin işlenmesi uygun değildir.

Hak ve silme talepleri: kataev.artem@gmail.com. Telegram'daki /erasepassport komutu ayrı Telegram-bot deposunu siler; HTTPS test deposunu silmez. Bu sistem resmî vize randevusu oluşturmaz.
