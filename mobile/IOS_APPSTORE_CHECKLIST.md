# Halal ma? — iOS және App Store шығару тізімі (алдағы міндеттер)

Қосымша толық нативті (React Native 0.88 + Expo SDK 58). App Store-ға шығарар алдында орындалатын 5 негізгі баптау:

1. **iOS баптаулары (`mobile/app.json`, `mobile/app.config.js`, `@BotFather`)**
   - `ios.bundleIdentifier` қосу (мысалы, `kz.halaldamu.app`).
   - `ios.associatedDomains: ["applinks:app694630658-login.tg.dev"]` қосу.
   - iOS рұқсат мәтіндерін (`NSCameraUsageDescription`, `NSLocationWhenInUseUsageDescription`, `NSPhotoLibraryUsageDescription`, `NSMicrophoneUsageDescription`, `NSSpeechRecognitionUsageDescription`) тексеру/толтыру.
   - `@BotFather` → `@halaldamu_bot` → Login Widget бөліміне Apple **Team ID** мен **Bundle ID** тіркеу (`apple-app-site-association` толтырылуы үшін).

2. **Sign in with Apple (App Store Guideline 4.8 — міндетті)**
   - Google / Telegram арқылы кіру бар болғандықтан, iOS-та нақты жұмыс істейтін Apple арқылы кіру қосу.
   - Мобильді жақта `expo-apple-authentication` қосу (`mobile/app/login.tsx`-та iOS батырмасын жалғау).
   - Бэкендте (`mobile_auth.py` / `mobile_api.py`) `POST /v1/auth/apple` + `APPLE_CLIENT_IDS` қосу (`APPLE` JWKS тексеруі дайын).

3. **iOS Google Sign-In және OCR қолдауы**
   - Қазір `mobile/modules/halal-google` мен `mobile/modules/halal-ocr` тек Android-қа жазылған.
   - iOS үшін Google OAuth / Sign-In және iOS Vision (немесе кросс-платформалық OCR) модулін қосу.

4. **Аккаунтты толық өшіру (App Store Guideline 5.1.1(v) — міндетті)**
   - Бэкендте `DELETE /v1/auth/me` нүктесін қосу (`app_users`, `app_identities`, `app_sessions` жазбаларын толық өшіру).
   - Профильдегі «Деректерімді өшіру» (`mobile/app/(tabs)/profile.tsx`) батырмасын сол нүктемен байланыстыру.

5. **App Store-ға жинау және жариялау**
   - Apple Developer Program (\$99/жыл) аккаунтын қосу.
   - `eas build --platform ios` (немесе macOS) арқылы IPA жинап, TestFlight → App Store Review арқылы өткізу.
