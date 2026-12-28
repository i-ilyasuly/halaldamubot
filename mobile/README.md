# Halal Damu · мобильді қосымша (Expo / React Native)

Android бірінші. Дизайн дерегі — Figma `HD Tokens` (түстер, радиус); эталон экран 393×852.

## Жүргізу
```
cd mobile && npm install
npx expo start            # Expo Go / эмулятор
npm run typecheck
```
Бэкенд URL: `EXPO_PUBLIC_API_BASE=https://…` (Cloud Function `mobile_api`).

## Figma-мен пикселге-піксел тексеру (веб)
```
npx expo export --platform web
node tools/figma-compare/serve.js &        # dist-ті :8099-да береді
# Figma скриншотын fig_light.png / fig_dark.png атымен қой (393×852, масштаб 1)
node tools/figma-compare/shot.js           # app_light.png / app_dark.png
python3 tools/figma-compare/diff.py        # айырмашылық %
python3 tools/figma-compare/bbox.py light  # элементтер шекарасы (Δ пиксель)
```
URL параметрлері (тек вебте): `?theme=dark|light`, `?inset=48` (жоғарғы safe-area эталондағыдай).

## Құрылым
- `app/` — Expo Router (`(tabs)/chat|scanner|places`)
- `src/theme/` — токендер, `useTheme`, қаріптер (Google Sans), `motion.ts` — қимыл ережесі
- `src/components/` — Icon, Chip, InputBar, TabBar, ChatEmpty…
- `src/theme/glyphs.ts` — иконкалар (Iconsax, MIT; тағамдардың бір бөлігі Lucide, ISC). Қолмен өзгертілмейді: тізімі `tools/icons/iconsax.json`, жинайтыны `tools/icons/iconsax.py`
- `assets/map/pin-*.png` — картадағы белгілер: мәртебе иконкасы өз түсімен. Түсі не иконкасы өзгерсе, `tools/icons/pins.py` қайта жүргізіледі
- `src/places/tags.ts` — картадағы атауы жазылған белгілер: қайсысының аты сыятынын есептейді; салатыны `Tag.tsx`. `CardDeck.tsx` — картаның астындағы сырғитын карточкалар, `PagerDots.tsx` — үш нүкте
- `src/components/Status.tsx`, `src/theme/status.ts` — мәртебе белгілері (халалдаму сайтындағыдай); `src/theme/hue.ts` — иконкалардың түсі
- `src/thinking/` — күту белгісі: фонсыз нүктелі белгі және үстімен жарық жүгіретін жазу (tools/thinking/README.md)
- `src/i18n/` — қазақша/орысша (орысша — ұсыныс, Патша бекітуі керек)
- `src/api/client.ts` — `/v1/search`, `/v1/barcode`, `/v1/sync/*`
