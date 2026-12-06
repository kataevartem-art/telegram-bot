# Интеграции Visa Slots Antalya — план подключения операторов (06.12.2026)

**Цель:** для каждого совершеннолетнего заявителя отдельно: создать официальный аккаунт/встать в разрешённую очередь → получать состояние заявки/доступные окна → резервировать только через официальный разрешённый интерфейс → получить официальный PNR/номер подтверждения → сообщить заявителю. Без официального ответа о бронировании система НЕ имеет права показывать «забронировано».

## Текущее состояние

| Оператор | Страны в текущем каталоге | Подтверждённый программный интерфейс для стороннего бронирования | Что можно сделать сейчас |
| --- | --- | --- | --- |
| **iDATA** | Италия, Германия | Нет подтверждения доступа | Создавать внутреннее досье, направлять на официальный сайт, запросить условия партнёрства. Для Италии требуются личная регистрация, CAPTCHA, SMS/email. |
| **VFS Global** | Направления VFS | Нет подтверждения доступа | Вести ссылки на официальные системы и объяснять очереди ожидания, запросить условия API/официального сотрудничества |
| **Kosmos Vize** | Греция | Нет подтверждения доступа | Ссылаться на официальную анкету/запись; сначала заявление, потом назначение; запросить разрешённые каналы |
| **BLS International** | Испания, Словакия | Нет подтверждения доступа | Вести ссылки на официальные сервисы; ряд процедур включает проверку лица |

### Проверенные официальные точки связи

- iDATA — https://idata.com.tr/en/contact
- VFS Global (запросы к бизнесу) — https://www.vfsglobal.com/en/individuals/contact.html; электронная почта для business queries: communications@vfsglobal.com
- Kosmos Vize — info@kosmosvize.com; https://www.kosmosvize.com.tr/
- BLS Spain Turkey — info.tr@blshelpline.com; https://turkey.blsspainvisa.com/istanbul/english/contact.php

**Важно:** адреса общей поддержки или communications не подтверждают существование публичного API и не являются разрешением использовать их порталы в автоматическом режиме.

### Требования к официальной интеграции

1. Юридически оформленный доступ к API/системе поставщика с подтверждением назначения, допустимых стран/типов виз/городов и технических лимитов.
2. Именованные пользовательские согласия, ограничения целей и законное основание передачи данных. Никакие паспортные файлы в API не передавать до подписания необходимых договоров и оценки KVKK.
3. Разделённые токены по операторам и пользователям, одноразовые вебхуки с подписью, идемпотентность операций, журналы доступа **без паспортных данных**.
4. Раздельные состояния `ACCOUNT_CREATED`, `WAITLIST_JOINED`, `SLOT_AVAILABLE`, `BOOKING_REQUESTED`, `BOOKED`, `REQUIRES_HUMAN`, `FAILED` — статус `BOOKED` только после проверки официального референса/PNR.
5. CAPTCHA, проверка лица, SMS/OTP и платёжные подтверждения **исключительно по правилам конкретного оператора**; никакого обхода и автоматизированного решения защитных проверок.
6. Ограничение одной заявки одним лицом, санкции при повторных бронях и учёт права на подачу по основному месту поездки/консульскому округу.
7. Бронирование платных услуг и списание средств — только после отдельного подтверждения пользователя и через официальный платёжный шлюз.

### Технические операции, которые можно реализовать при наличии доступа

`provider.register_account(applicant_reference)` → `provider.join_waitlist(country, city, category)` → `provider.check_availability(...)` → `provider.book_slot(...)` → `provider.verify_booking(reference)`.

Без действующих учётных данных/договора конкретного оператора эти операции должны оставаться в состоянии `NOT_CONNECTED`, без имитации результата.

## Проект письма на турецком (для каждого официального оператора)

**Тема:** Antalya'da bireysel Schengen vize randevuları için yetkili teknik entegrasyon talebi

Merhaba,

Visa Slots Antalya adında, Antalya'da bireysel Schengen vize başvuru randevularını kolaylaştırmaya yönelik bir dijital hizmet geliştiriyoruz. Amacımız başvuru sahiplerinin açık rızası ve ilgili mevzuat doğrultusunda, yalnızca kurumunuzun **izin verdiği resmî entegrasyon kanalları** üzerinden randevu uygunluğunu öğrenmek, mümkünse bekleme listesine kayıt ve randevu işlemlerini gerçekleştirmektir.

Bu amaçla üçüncü taraflar için resmî API, iş ortaklığı, acente yetkilendirmesi ya da kurumsal entegrasyon seçeneğiniz bulunup bulunmadığını öğrenmek istiyoruz. Varsa yetkilendirme şartları, teknik dokümantasyon, veri koruma sözleşmesi, desteklenen randevu türleri ve kullanılabilecek test ortamı hakkında bilgi rica ederiz.

CAPTCHA, kimlik doğrulama, SMS veya ödeme mekanizmalarının atlatılması söz konusu değildir; tüm işlemler kurumunuzun şartları kapsamında yapılacaktır.

İletişim: kataev.artem@gmail.com

Saygılarımızla,
Artem Kataev
Visa Slots Antalya

## Источники

- iDATA: https://it-tr-appointment.idata.com.tr/en/faq
- iDATA заявление о посредниках: https://idata.com.tr/ita/en/announcements/public-statement-1
- VFS бизнес-контакт: https://www.vfsglobal.com/en/individuals/contact.html
- Kosmos: https://www.kosmosvize.com.tr/tr-tr/randevual
- BLS: https://turkey.blsspainvisa.com/istanbul/english/
- KVKK (ст.9, передача за рубеж): https://www.kvkk.gov.tr/Icerik/6649/Personal-Data-Protection-Law
