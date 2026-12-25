package kz.halaldamu.ocr

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlin.math.hypot

/** Жылдам оқырман: латын жазуы, толық сападағы бүкіл кадр. Кирилл мен қазақшаны білмейді, оны Ocr оқиды. */
class LatinReader {
  private val client = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)

  /** Координаттар тік кадр пиксельдерімен. Фон ағынынан шақырылады. */
  fun read(b: Bitmap, rotation: Int): List<Line> =
    Tasks.await(client.process(InputImage.fromBitmap(b, rotation))).textBlocks.flatMap { it.lines }.mapNotNull { l ->
      val p = l.cornerPoints ?: return@mapNotNull null
      if (p.size < 4) return@mapNotNull null
      val q = FloatArray(8) { i -> if (i % 2 == 0) p[i / 2].x.toFloat() else p[i / 2].y.toFloat() }
      Line(q, hypot(q[6] - q[0], q[7] - q[1]), l.text, l.confidence)
    }

  fun close() = client.close()
}
