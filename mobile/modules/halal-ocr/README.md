# halal-ocr
Қаптамадағы жазуды телефонның өзінде, интернетсіз оқиды (Android).
Модельдер: PaddleOCR PP-OCRv5 mobile (det + cyrillic rec), Apache-2.0, huggingface.co/PaddlePaddle.
Салмақтары `tools/ocr/shrink_model.py` арқылы float16 түрінде сақталған (12,9 → 6,6 МБ; APK 50 МБ-тан аспауы керек, Telegram боты одан үлкенін жібермейді).
Кадрлар `patches/expo-camera` ішіндегі FrameTap арқылы келеді: сурет ешқайда жіберілмейді де, сақталмайды да.
