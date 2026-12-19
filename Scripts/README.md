# Скрипти

Скрипти призначені для роботи з Unreal Engine PAK v5 та LOCRES v1 у межах цього проєкту.

- t.py — допоміжні функції читання PAK-індексу.
- lr.py — парсер LOCRES v1.
- build.py — старий експериментальний збирач; не використовувати для релізів без окремої перевірки.
- build_e01_release.py — перевірений збирач повного E01 PAK і ZIP: перевіряє оригінальні PAK v5, читає LOCRES v1, зіставляє GT/VO, створює чотири LOCRES для `en` та `en-US`, додає сім шрифтів і повторно перевіряє всі файли. Для релізу використовуй ім'я `TME-WindowsNoEditor-ZZZ_Ukrainian_E01_P.pak`.
- build_e03_release.py — аналогічний перевірений збирач E03; очікує повний набір JSON-перекладу та створює один PAK із чотирма ресурсами E03 і сімома шрифтами. Для релізного PAK слід використовувати суфікс `_P.pak`, щоб пакет мав пріоритет під час завантаження.
- tme_pak_tool.py — індексація PAK і вибіркове витягування файлів за ключовими словами.

Потрібен Python 3. Перевіряйте скрипти на копіях файлів і не запускайте запис поверх оригінальних PAK.

Скрипт tr_auto.py з переданого архіву викликає зовнішній Claude API. Оскільки цей проєкт ведеться без платних перекладацьких API, він не є частиною основного процесу перекладу й не використовується.


## Збірка повної локалізації E01

Потрібні два локальні архіви, які не додаються до репозиторію:

- оригінальний `TME-WindowsNoEditor-E1-Localization.pak`;
- `TME-WindowsNoEditor-ZZZ_Ukrainian_P.pak` з сімома шрифтами.

Команда з кореня репозиторію:

```powershell
python Scripts/build_e01_release.py `
  --source-pak "TME-WindowsNoEditor-E1-Localization.pak" `
  --fonts-pak "TME-WindowsNoEditor-ZZZ_Ukrainian_P.pak" `
  --translations "Translations/E01" `
  --output "Build/TME-WindowsNoEditor-ZZZ_Ukrainian_E01_P.pak" `
  --zip "Build/TellMeWhy_Ukrainian_E01_Windows_Steam.zip"
```

Скрипт не змінює вихідні архіви. Він завершується з помилкою, якщо не збігається кількість ключів, є неоднозначне зіставлення, втрачено таймінг-маркери/плейсхолдери, пошкоджено PAK-індекс або побайтна перевірка зібраних ресурсів не проходить. ZIP має містити рівно один PAK. Імена релізних PAK для всіх епізодів узгоджено за шаблоном `TME-WindowsNoEditor-ZZZ_Ukrainian_E0N_P.pak`; вхідний файл шрифтів `TME-WindowsNoEditor-ZZZ_Ukrainian_P.pak` — це оригінальна назва локального джерела, не назва нового E01-релізу.


## Збірка повної локалізації E03

Потрібні два локальні PAK-файли, які не додаються до репозиторію:

- оригінальний `TME-WindowsNoEditor-E3-Localization.pak`;
- `TME-WindowsNoEditor-ZZZ_Ukrainian_P.pak` або більший `TME-WindowsNoEditor-ZZZ_Ukrainian_P(1).pak` із сімома шрифтами.

Команда з кореня репозиторію:

```powershell
python Scripts/build_e03_release.py `
  --source-pak "TME-WindowsNoEditor-E3-Localization.pak" `
  --fonts-pak "TME-WindowsNoEditor-ZZZ_Ukrainian_P.pak" `
  --translations "Translations/E03" `
  --output "Build/TME-WindowsNoEditor-ZZZ_Ukrainian_E03_P.pak" `
  --zip "Build/TellMeWhy_Ukrainian_E03_Windows_Steam.zip"
```

Збирач перевіряє PAK v5 та LOCRES v1, відповідність ключів GT/VO, маркери таймінгу й плейсхолдери, сім шрифтів, склад вихідного PAK, контрольні суми та цілісність ZIP. Перекладні JSON-файли не змінюються.
