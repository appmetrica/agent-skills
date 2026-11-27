# Документация для диагностики

Используй как навигацию: читай страницы выбранной технологии и симптома,
затем нужный справочник API, changelog и миграции. Здесь нет постоянных значений
таймаутов, версий и правил SDK. Если адрес изменился, найди страницу через
официальную английскую документацию и прочитай её содержимое.

## Нативный Android

- [SDK integration](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/quick-start)
  — зависимости, требования к сборке и активация.
- [Library features](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-features)
  — процессы и особенности работы библиотеки, если они относятся к симптому.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-operations)
  — события, payload, согласие/отправка, репортеры и буфер.
- [Tracking user activity](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-listen)
  — жизненный цикл и сессии.
- [Logging](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-logs)
  и [Error descriptions](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-errors)
  — получение наблюдений и известные диагностические ветки.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/android/changelog-android)
  — проверь применимость к версии проекта; пример старой ошибки не доказывает
  ту же причину у текущей сборки.

Исходные факты: вариант Gradle-сборки, разрешённые зависимости, итоговый manifest,
активация и вызовы аналитики в приложении, логи соответствующего процесса/запуска.

## Нативный iOS

- [SDK integration](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/quick-start)
  — зависимости, модули, требования и активация.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/ios-operations)
  — события, ошибки вызова, управление отправкой и настройки сессий.
- [Swift reference](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/swift/AppMetrica)
  — вход в справочник; выбери язык приложения и нужные классы конфигурации.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/ios/changelog-ios)
  — изменения жизненного цикла и совместимость для фактической версии.

Исходные факты: таргет/scheme и конфигурация Xcode, способ зависимостей,
`Podfile.lock` или `Package.resolved`, используемый lifecycle приложения/сцен,
активация, логи сборки и конкретного запуска. Разделы о lifecycle и логировании
найди в навигации документации выбранной версии.

## Flutter

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/flutter/analytics/quick-start)
  — подключение и активация плагина.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/flutter/analytics/flutter-operations)
  — события, ручное управление lifecycle, отправка и конфигурация.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/flutter/changelog)
  — совместимость Flutter/Dart, изменения плагина и нативных зависимостей.

Проверь `pubspec.lock`, настройки нативных проектов и их разрешённые зависимости
отдельно на каждой ОС. Проследи путь Dart → плагин → нативная часть;
не считай версию нативного SDK из changelog доказательством версии сборки.

## React Native

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/quick-start)
  — разделы React Native CLI/Expo, подготовка нативной части и сборка.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/react-native-operations)
  — события, управление отправкой и lifecycle.
- [Methods](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/methods)
  и [Changelog](https://appmetrica.yandex.com/docs/en/sdk/react-native/changelog)
  — доступность API, настройки, совместимость версий/архитектуры.

Проверь lock-файл пакетного менеджера, режим CLI/Expo, фактически запускаемый
бинарник, версию/архитектуру React Native и разрешённые SDK Android/iOS.
Сопоставь JS-подписки, вызовы нативной части и время воспроизведения.

## Unity

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/quick-start)
  — установка, разрешение нативных зависимостей и активация.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/unity-operations)
  — события, отправка, lifecycle и настройки.
- [Methods](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/methods)
  и [Changelog](https://appmetrica.yandex.com/docs/en/sdk/unity/changelog)
  — API и изменения версий; следуй ссылкам на официальный справочник.

Установи способ установки и версию плагина, проверь `Packages/manifest.json`
и `packages-lock.json`, если используются, и разрешённые зависимости экспортов
Android/iOS. Различай Editor и мобильную сборку; проверь объекты/подписки,
переживающие смену сцен, по фактическому коду проекта.

## Доставка и отчёты

- [Events](https://appmetrica.yandex.com/docs/en/data-collection/about-events)
  — интерпретация payload и отличия отображения от экспорта.
- [Events report](https://appmetrica.yandex.com/docs/en/mobile-reports/events-report)
  — период, часовой пояс, фильтры, метрики и Troubleshooting.
- [Logs API](https://appmetrica.yandex.com/docs/en/mobile-api/logs/about)
  — события и начала сессий без агрегации; перед чтением выбери endpoint,
  проверь авторизацию, доступность, временную ось и ограничения.

Для симптома о сессиях перейди также к определению выбранной метрики и отчёта
через навигацию Reports and workspaces. Доступ к API не подразумевается наличием
SDK API key; если источник недоступен, зафиксируй границу доказательств.
