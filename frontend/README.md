# UnitPulse · React-интерфейс

Это ранняя версия интерфейса UnitPulse. Основной дашборд и инструкции по запуску описаны в [README проекта](../README.md).

## Локальная разработка

В корне проекта запустите Python API командой `python server.py`. Из каталога `frontend` установите зависимости и запустите Vite.

```powershell
npm.cmd install
npm.cmd run dev
```

Дашборд доступен по адресу [http://localhost:5173](http://localhost:5173). Запросы к `/api` Vite перенаправляет на порт 8000. При необходимости путь к API задаётся через `VITE_API_URL` и должен включать префикс `/api`.

## Статическая сборка

React умеет работать с выгрузками из `src/data/` и локальными загрузками в браузере.

```powershell
$env:VITE_CLIENT_ONLY = 'true'
npm.cmd run build
Remove-Item Env:VITE_CLIENT_ONLY
```

Готовые файлы находятся в `dist/`. Для проверки парсера и расчётов запустите `node tests/analytics.test.js`.
