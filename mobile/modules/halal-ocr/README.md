# halal-ocr
Қаптамадағы жазуды телефонның өзінде, интернетсіз оқиды және тауарларға 60–120 FPS натив ұяшық жабыстырады (Android).
Модельдер: PaddleOCR PP-OCRv5 mobile (det + cyrillic rec), Apache-2.0, huggingface.co/PaddlePaddle.
Салмақтары `tools/ocr/shrink_model.py` арқылы float16 түрінде сақталған (12,9 → 6,6 МБ; APK 50 МБ-тан аспауы керек, Telegram боты одан үлкенін жібермейді).
Кадрлар `patches/expo-camera` ішіндегі FrameTap арқылы нөлдік көшірумен (zero-copy `InputImage`) келеді.
Жұмыс бөлінісі:
- `ProductFinder` (Google ML Kit `STREAM_MODE` дайын C++ трекері, `trackingId`) тауарларды 30 FPS табады және соңынан ереді;
- `OverlayStore` + `ScannerOverlayView` (натив Android `Canvas`, 60–120 FPS) бұрыш жақтаулары мен статус таблеткасын JS көпірінсіз тікелей сызады;
- `LatinReader` (ML Kit) мен `Ocr` (PaddleOCR ONNX) жазуды оқиды;
- Телефон танымаған тауардың қиындысы пайдаланушы келіскенде ғана `/v1/identify` қызметіне жіберіледі (`src/scanner/cloudConsent.ts`); сақталмайды.
