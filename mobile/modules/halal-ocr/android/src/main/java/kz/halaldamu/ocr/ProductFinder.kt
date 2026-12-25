package kz.halaldamu.ocr

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.objects.ObjectDetection
import com.google.mlkit.vision.objects.defaults.ObjectDetectorOptions

/** Кадрдағы тауарлардың орнын табады (не екенін білмейді). Координаттар 0..1: [сол, үст, оң, аст]. */
class ProductFinder {
  private val client = ObjectDetection.getClient(
    ObjectDetectorOptions.Builder().setDetectorMode(ObjectDetectorOptions.SINGLE_IMAGE_MODE).enableMultipleObjects().build()
  )

  fun find(b: Bitmap, rotation: Int): List<FloatArray> {
    val turned = rotation == 90 || rotation == 270
    val w = (if (turned) b.height else b.width).toFloat(); val h = (if (turned) b.width else b.height).toFloat()
    return Tasks.await(client.process(InputImage.fromBitmap(b, rotation))).map { o ->
      val r = o.boundingBox
      floatArrayOf((r.left / w).coerceIn(0f, 1f), (r.top / h).coerceIn(0f, 1f), (r.right / w).coerceIn(0f, 1f), (r.bottom / h).coerceIn(0f, 1f))
    }
  }

  fun close() = client.close()
}
